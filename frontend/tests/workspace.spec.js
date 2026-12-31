import { test, expect } from '@playwright/test'
import { Buffer } from 'node:buffer'
import { zipSync, strToU8 } from 'fflate'
import { PDFDocument } from 'pdf-lib'
import { randomUUID } from 'node:crypto'
import process from 'node:process'

const routes = [
  '/',
  '/welcome',
  '/login',
  '/register',
  '/chat',
  '/search',
  '/analysis',
  '/compare',
  '/graph',
  '/analytics',
  '/settings',
  '/inspector',
]
async function account(page) {
  test.skip(
    !process.env.DOCUMIND_BROWSER_URL,
    'Use the isolated PostgreSQL browser runner',
  )
  await page.goto('/register')
  const password = randomUUID()
  await page.getByLabel('Full name').fill('Library Reader')
  await page.getByLabel('Email').fill(randomUUID() + '@example.com')
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByLabel('Confirm password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL(/\/dashboard$/)
}
test('document routes require login', async ({ page }) => {
  for (const path of ['/upload', '/documents', '/documents/missing']) {
    await page.goto(path)
    await expect(page).toHaveURL(/\/login$/)
  }
})
async function navigate(page, label) {
  const menu = page.getByLabel('Open navigation')
  if (await menu.isVisible()) await menu.click()
  await page
    .locator('nav')
    .getByRole('link', { name: label, exact: true })
    .click()
}
function word(name, text) {
  const xml =
    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>' +
    text +
    '</w:t></w:r></w:p></w:body></w:document>'
  return {
    name,
    mimeType:
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    buffer: Buffer.from(
      zipSync({
        'word/document.xml': strToU8(xml),
        '[Content_Types].xml': strToU8(
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        ),
        '_rels/.rels': strToU8(
          '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="word/document.xml" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/></Relationships>',
        ),
      }),
    ),
  }
}
async function pdf() {
  const file = await PDFDocument.create()
  for (const line of ['Introduction', 'Evidence on second page'])
    file.addPage().drawText(line, { x: 30, y: 500 })
  return {
    name: 'article.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from(await file.save()),
  }
}
for (const mode of ['light', 'dark'])
  test('routes fit in ' + mode, async ({ page }) => {
    test.setTimeout(90000)
    const errors = []
    page.on('pageerror', (e) => errors.push(e.message))
    await page.addInitScript(
      (theme) => localStorage.setItem('theme', theme),
      mode,
    )
    for (const path of routes) {
      await page.goto(path)
      await expect(page.locator('main')).toBeVisible()
      await expect(page.locator('.app')).toHaveAttribute('data-theme', mode)
      expect(new URL(page.url()).pathname).toBe(path)
      await page.evaluate(() => document.fonts.ready)
      expect(
        await page.evaluate(() => document.body.scrollWidth <= innerWidth),
        path,
      ).toBe(true)
    }
    expect(errors).toEqual([])
  })

test('persistent DOCX library, search, graph, comparison, analytics and removal', async ({
  page,
}) => {
  test.setTimeout(150000)
  await account(page)
  await page.goto('/upload')
  await page.getByLabel('Choose files').setInputFiles([
    word('alpha.docx', 'Document review नमस्ते original'),
    word('beta.docx', 'Document review नमस्ते revised'),
    {
      name: 'bad.pdf',
      mimeType: 'application/pdf',
      buffer: Buffer.from('not a pdf'),
    },
  ])
  await expect(page.getByRole('alert')).toContainText('bad.pdf', {
    timeout: 15000,
  })
  await page.getByText('Open library').click()
  await page.getByLabel('Filter by name').fill('alpha')
  await expect(page.getByText('beta.docx')).toHaveCount(0)
  await page.getByLabel('File type').selectOption('png')
  await page.getByText('Reset filters').click()
  await page.getByText('alpha.docx').click()
  await expect(page.locator('.extracted-body')).toContainText('नमस्ते original', {
    timeout: 30000,
  })
  await page.getByText('Analyze', { exact: true }).click()
  await expect(page.getByText('Frequent terms')).toBeVisible()
  const requested = new Set()
  page.on('request', (request) => {
    if (request.url().endsWith('/extraction')) requested.add(request.url())
  })
  await navigate(page, 'Compare')
  const original = page.getByRole('combobox', { name: 'Original' })
  await expect(original).toBeVisible()
  expect(requested.size).toBe(0)
  await original.selectOption({ label: 'alpha.docx' })
  await page.getByLabel('Revision').selectOption({ label: 'beta.docx' })
  await expect(
    page.getByRole('heading', { name: 'Removed words' }),
  ).toBeVisible({ timeout: 30000 })
  expect(requested.size).toBe(2)
  await expect(page.locator('del')).toContainText('original')
  await expect(page.locator('ins')).toContainText('revised')
  await navigate(page, 'Knowledge graph')
  await expect(page.locator('.netfiles a')).toHaveCount(2, { timeout: 90000 })
  await navigate(page, 'AI assistant')
  await page
    .getByRole('textbox', { name: 'Question', exact: true })
    .fill('नमस्ते')
  await page.getByText('Open keyword search').click()
  await expect(page).toHaveURL(/\/search$/)
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await expect(page.locator('mark')).toHaveCount(2, { timeout: 90000 })
  await navigate(page, 'Analytics')
  await expect(page.getByText(/DOCX 2/)).toBeVisible()
  await expect(page.locator('.recharts-surface').first()).toBeVisible()
  await navigate(page, 'My documents')
  await page.getByText('alpha.docx').click()
  await page.getByLabel('Remove file').click()
  await page.getByRole('button', { name: 'Remove document' }).click()
  await expect(page.locator('.file-row')).toHaveCount(1)
  await navigate(page, 'Settings')
  await page.getByText('Clear session').click()
  await page.getByText('Confirm clear').click()
  await navigate(page, 'Dashboard')
  await expect(page.getByText('beta.docx')).toBeVisible()
})

test('PDF text results open the matching rendered page', async ({ page }) => {
  test.setTimeout(90000)
  await account(page)
  await page.goto('/upload')
  const file = await pdf()
  await page.getByLabel('Choose files').setInputFiles(file)
  await expect(page.getByText('article.pdf', { exact: true })).toHaveCount(2, {
    timeout: 15000,
  })
  await page.getByLabel('Choose files').setInputFiles(file)
  await expect(page.getByRole('alert')).toContainText('already in your library')
  await page.reload()
  await expect(page.locator('.file-row')).toHaveCount(1)
  await page.keyboard.press('Control+k')
  await page.getByLabel('Search phrase').fill('evidence')
  await page.getByRole('spinbutton', { name: 'Page', exact: true }).fill('2')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await page.getByText(/article.pdf · Page 2/).click({ timeout: 70000 })
  await expect(page.getByText('Page 2 of 2')).toBeVisible()
  await expect(page.locator('.extracted-body')).toContainText(
    'Evidence on second page',
    { timeout: 30000 },
  )
  await expect(page.locator('.extraction')).toContainText('Digital PDF')
  const saved = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Download' }).click()
  const download = await saved
  expect(download.suggestedFilename()).toBe(file.name)
  const parts = []
  for await (const part of await download.createReadStream()) parts.push(part)
  expect(Buffer.concat(parts).equals(file.buffer)).toBe(true)
  await download.delete()
  await expect
    .poll(() => page.locator('canvas').evaluate((c) => c.height))
    .toBe(1400)
  await expect
    .poll(() =>
      page.locator('canvas').evaluate((c) => {
        const data = c
          .getContext('2d')
          .getImageData(0, 0, c.width, c.height).data
        return data.some(
          (value, i) => i % 4 === 0 && value < 120 && data[i + 3] === 255,
        )
      }),
    )
    .toBe(true)
  await page.getByLabel('Previous page').click()
  await expect(page.getByText('Page 1 of 2')).toBeVisible()
  await expect(page.locator('.extracted-body')).toContainText('Introduction')
  await page.getByLabel('Next page').click()
  await expect(page.getByText('Page 2 of 2')).toBeVisible()
})
test('ranked search pages, format filter and match evidence', async ({
  page,
}) => {
  test.setTimeout(180000)
  await account(page)
  const file = await PDFDocument.create()
  for (let i = 1; i <= 6; i++) {
    file
      .addPage()
      .drawText(
        'Orchard inventory record for section ' + i + ' of the annual review',
        { x: 30, y: 500 },
      )
  }
  await page.goto('/upload')
  await page.getByLabel('Choose files').setInputFiles({
    name: 'inventory.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from(await file.save()),
  })
  await page.locator('a.file-row').filter({ hasText: 'inventory.pdf' }).click()
  await expect(page.locator('.index-panel').getByRole('status')).toHaveText(
    'Ready',
    { timeout: 120000 },
  )
  await page.goto('/search')
  await page.getByRole('button', { name: 'Keyword', exact: true }).click()
  await page.getByLabel('Search phrase').fill('orchard')
  const submit = page.getByRole('button', { name: 'Search', exact: true })
  await page.getByLabel('File format').selectOption('docx')
  await submit.click()
  await expect(page.getByText('No matching passages')).toBeVisible()
  await page.getByLabel('File format').selectOption('pdf')
  await submit.click()
  const cards = page.locator('.passage')
  await expect(cards).toHaveCount(5)
  const first = await cards.locator('a').first().getAttribute('href')
  await cards.first().getByText('Why this result?').click()
  await expect(
    cards.first().getByText(/Matching terms include orchard/),
  ).toBeVisible()
  await page.getByRole('button', { name: 'Next results' }).click()
  await expect(cards).toHaveCount(1)
  await expect(cards.first()).toContainText('#6')
  await expect(
    page.getByRole('button', { name: 'Next results' }),
  ).toBeDisabled()
  expect(
    await page.evaluate(() => document.body.scrollWidth <= innerWidth),
  ).toBe(true)
  await page.getByRole('button', { name: 'Previous results' }).click()
  await expect(cards).toHaveCount(5)
  await expect(cards.locator('a').first()).toHaveAttribute('href', first)
})

test('image drop, preview and persistence', async ({ page }) => {
  await account(page)
  await page.goto('/upload')
  await expect(page.getByText('Browse files')).toBeEnabled()
  const files = await page.evaluateHandle(async () => {
    const transfer = new DataTransfer()
    const canvas = document.createElement('canvas')
    for (const type of ['png', 'jpeg']) {
      const blob = await new Promise((resolve) =>
        canvas.toBlob(resolve, 'image/' + type),
      )
      transfer.items.add(new File([blob], 'scan.' + type, { type: blob.type }))
    }
    return transfer
  })
  await page.locator('.drop').dispatchEvent('drop', { dataTransfer: files })
  await expect(page.locator('a.file-row')).toHaveCount(2, { timeout: 15000 })
  await page.locator('a.file-row').filter({ hasText: 'scan.jpeg' }).click()
  await expect(page.getByAltText('scan.jpeg')).toBeVisible()
  await page.reload()
  await expect(page.getByAltText('scan.jpeg')).toBeVisible()
  await page.getByLabel('Remove file').click()
  await page.getByText('Cancel').click()
  await expect(page.getByAltText('scan.jpeg')).toBeVisible()
  expect(
    await page.evaluate(() => document.body.scrollWidth <= innerWidth),
  ).toBe(true)
})
test('public navigation, guest access and sidebar', async ({ page }) => {
  await page.goto('/welcome')
  await page.getByRole('link', { name: 'Log in' }).click()
  await expect(page.locator('input[type=password]')).toBeEnabled()
  await page.getByText('Create an account').click()
  await expect(page.getByLabel('Full name')).toBeEnabled()
  await page.getByText('Continue as guest').click()
  await expect(page.getByText('Recent documents')).toBeVisible()
  const open = page.getByLabel('Open navigation')
  if (await open.isVisible()) {
    await open.click()
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog')).toHaveCount(0)
  } else {
    await page.getByLabel('Toggle sidebar').click()
    await expect(page.locator('aside')).toBeHidden()
  }
})

test('OCR text and confidence persist after refresh, failed extraction can retry', async ({
  page,
}) => {
  test.setTimeout(150000)
  await account(page)
  await page.goto('/upload')
  const images = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = 920
    canvas.height = 210
    const ctx = canvas.getContext('2d')
    ctx.fillStyle = 'white'
    ctx.fillRect(0, 0, 920, 210)
    const blank = canvas.toDataURL()
    ctx.font = '62px Arial'
    ctx.fillStyle = 'black'
    ctx.fillText('INVOICE TOTAL 4826', 40, 130)
    return [canvas.toDataURL(), blank]
  })
  await page.getByLabel('Choose files').setInputFiles(
    images.map((image, index) => ({
      name: index ? 'blank.png' : 'invoice.png',
      mimeType: 'image/png',
      buffer: Buffer.from(image.split(',')[1], 'base64'),
    })),
  )
  await expect(page.locator('a.file-row')).toHaveCount(2, { timeout: 15000 })
  await page.locator('a.file-row').filter({ hasText: 'invoice.png' }).click()
  await expect(page.locator('.extracted-body')).toContainText('4826', {
    timeout: 100000,
  })
  await expect(page.locator('.extraction')).toContainText(
    'Mean line confidence',
  )
  await page.reload()
  await expect(page.locator('.extracted-body')).toContainText('4826')
  await page.goto('/documents')
  await page.locator('a.file-row').filter({ hasText: 'blank.png' }).click()
  await page
    .getByRole('button', { name: 'Retry extraction' })
    .click({ timeout: 40000 })
  await expect(page.locator('.extraction')).toContainText('Attempt 2', {
    timeout: 40000,
  })
  await expect(page.getByRole('link', { name: 'Download' })).toBeVisible()
})

test('page-linked insights and category override survive reload', async ({
  page,
}) => {
  test.setTimeout(180000)
  await account(page)
  await page.goto('/upload')
  const doc = await PDFDocument.create()
  doc.addPage().drawText('Machine learning algorithms', { x: 30, y: 500 })
  doc.addPage().drawText('Contact reader@example.com', { x: 30, y: 500 })
  await page.getByLabel('Choose files').setInputFiles({
    name: 'insights.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from(await doc.save()),
  })
  await page.locator('a.file-row').filter({ hasText: 'insights.pdf' }).click()
  await expect(page.getByLabel('Correct category')).toBeVisible({
    timeout: 90000,
  })
  const panel = page.locator('.index-panel')
  await expect(panel.getByRole('status')).toHaveText('Ready', {
    timeout: 90000,
  })
  await expect(panel).toContainText('intfloat/multilingual-e5-small')
  await expect(panel).toContainText('384')
  await expect(panel.locator('.index-metrics h3')).toHaveText([
    '2',
    '2',
    '2',
    '384',
  ])
  await panel.getByRole('button', { name: 'Reprocess index' }).click()
  await expect(
    page.getByText('Index is current. Existing vectors retained.'),
  ).toBeVisible()
  await page.getByLabel('Correct category').selectOption('Legal Document')
  await page.getByRole('button', { name: 'Save category' }).click()
  await expect(page.getByText('Corrected category')).toBeVisible()
  await page.reload()
  await expect(page.getByLabel('Correct category')).toHaveValue(
    'Legal Document',
  )
  await page.getByRole('button', { name: /reader@example.com/ }).click()
  await expect(page.locator('.extracted-body')).toContainText(
    'reader@example.com',
  )
  await expect(page.getByText('Page 2 of 2')).toBeVisible()
  await page.getByLabel('Correct category').selectOption('')
  await page.getByRole('button', { name: 'Save category' }).click()
  await expect(
    page.getByText('Document category', { exact: true }),
  ).toBeVisible()
  await page.keyboard.press('Control+k')
  await page.getByLabel('Search within').selectOption({ label: 'insights.pdf' })
  for (const mode of ['Keyword', 'Semantic', 'Hybrid']) {
    await page.getByRole('button', { name: mode, exact: true }).click()
    await page
      .getByLabel('Search phrase')
      .fill(mode === 'Keyword' ? '"Machine learning"' : 'machine learning')
    if (mode === 'Hybrid')
      await page.getByRole('button', { name: /Rerank results/ }).click()
    await page.getByRole('button', { name: 'Search', exact: true }).click()
    const top = page.locator('.passage').first()
    await expect(top).toContainText('insights.pdf \u00b7 Page 1', {
      timeout: 60000,
    })
    await expect(top).toContainText(
      mode === 'Keyword' ? 'BM25' : mode === 'Semantic' ? 'Cosine' : 'Reranker',
    )
    if (mode === 'Keyword') await expect(top.locator('mark')).toHaveCount(2)
  }
  expect(
    await page.evaluate(() => document.body.scrollWidth <= innerWidth),
  ).toBe(true)
})

test('live assistant cites an uploaded page and persists the turn', async ({
  page,
}, testInfo) => {
  test.skip(
    process.env.DOCUMIND_TEST_LLM !== '1',
    'Explicit local or authorized provider required',
  )
  test.setTimeout(240000)
  await account(page)
  await page.goto('/upload')
  await page.getByLabel('Choose files').setInputFiles(await pdf())
  await page.locator('a.file-row').filter({ hasText: 'article.pdf' }).click()
  await expect(page.locator('.index-panel').getByRole('status')).toHaveText(
    'Ready',
    { timeout: 90000 },
  )
  await page.goto('/chat')
  await page
    .getByRole('combobox', { name: 'Sources' })
    .selectOption({ label: 'article.pdf' })
  await page
    .getByRole('textbox', { name: 'Question', exact: true })
    .fill('What text mentions evidence?')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const evidence = page.locator('.turn.assistant summary').first()
  await expect(evidence).toContainText('article.pdf \u00b7 Page 2', {
    timeout: 120000,
  })
  expect(
    await page.evaluate(() => document.body.scrollWidth <= innerWidth),
  ).toBe(true)
  await page.reload()
  await page.locator('.chat-list button').first().click()
  if (testInfo.project.name === 'desktop') {
    page.once('dialog', (dialog) => dialog.accept('Reading notes'))
    await page.getByRole('button', { name: 'Rename' }).click()
    await expect(page.locator('.chat-list')).toContainText('Reading notes')
    await page.getByRole('button', { name: 'Regenerate' }).click()
    await page.getByRole('button', { name: 'Stop generation' }).click()
    await expect(page.getByRole('alert')).toContainText('Generation stopped')
    await page.getByRole('button', { name: 'Regenerate' }).click()
    await expect(page.getByRole('button', { name: 'Regenerate' })).toBeVisible({
      timeout: 90000,
    })
    await expect(page.locator('.turn.assistant')).toHaveCount(1)
  }
  await evidence.click()
  await expect(page.locator('.evidence blockquote').first()).toContainText(
    /evidence/i,
  )
  await page.getByText('Open page 2', { exact: true }).first().click()
  await expect(page.getByText('Page 2 of 2')).toBeVisible()
  await page.goto('/chat')
  await page.locator('.chat-list button').first().click()
  page.once('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: 'Clear history' }).click()
  await expect(page.locator('.turn')).toHaveCount(0)
})

test('generate, reopen, export and compare saved reports', async ({ page }) => {
  test.setTimeout(150000)
  await account(page)
  await page.goto('/upload')
  await page
    .getByLabel('Choose files')
    .setInputFiles([
      word('plan-one.docx', 'Storage capacity was 12 GB.'),
      word('plan-two.docx', 'Storage capacity was 16 GB.'),
    ])
  await page.locator('a.file-row').filter({ hasText: 'plan-one.docx' }).click()
  await page.getByText('Analyze', { exact: true }).click()
  const summary = page.getByRole('button', { name: 'Generate summary' })
  await expect(summary).toBeEnabled({ timeout: 90000 })
  await summary.click()
  await expect(page.locator('.report-evidence').first()).toContainText(
    '12 GB',
    { timeout: 20000 },
  )
  await page.reload()
  await page
    .getByLabel('Report history')
    .selectOption({ index: 1 }, { timeout: 30000 })
  const download = page.waitForEvent('download')
  await page.getByText('Export PDF').click()
  expect((await download).suggestedFilename()).toMatch(/pdf$/)
  await page.locator('.report-evidence a').first().click()
  await expect(page.locator('.extracted-body')).toContainText('12 GB')
  await navigate(page, 'Compare')
  await page.getByLabel('Original').selectOption({ label: 'plan-one.docx' })
  await page.getByLabel('Revision').selectOption({ label: 'plan-two.docx' })
  await page
    .getByRole('button', { name: 'Generate comparison' })
    .click({ timeout: 60000 })
  await expect(page.locator('.matrix')).toContainText('16 GB', {
    timeout: 20000,
  })
  await expect(page.locator('.matrix')).toContainText('12 GB')
  expect(
    await page.evaluate(() => document.body.scrollWidth <= innerWidth),
  ).toBe(true)
})

test('knowledge graph exploration and source navigation', async ({ page }) => {
  test.setTimeout(150000)
  await account(page)
  await page.goto('/graph')
  await expect(page.getByText('No matching entities')).toBeVisible()
  await page.goto('/upload')
  await page
    .getByLabel('Choose files')
    .setInputFiles(
      word(
        'network.docx',
        'Alice Smith works for Orion Labs. Project Atlas uses Python.',
      ),
    )
  await expect(page.locator('.file-row')).toHaveCount(1, { timeout: 20000 })
  await page.goto('/graph')
  await expect(page.locator('.netmap canvas').first()).toBeVisible({
    timeout: 90000,
  })
  await page.getByLabel('Zoom in').click()
  await page.getByLabel('Fit graph').click()
  await page.getByLabel('Entity type').selectOption('Person')
  await page.getByLabel('Search entities').fill('Alice Smith')
  await expect(page.locator('.netdetails h2')).toHaveText('Alice Smith')
  await page.getByText('Expand related entities').click()
  await expect(page.locator('.netdetails')).toContainText('WORKS FOR')
  await page.getByLabel('Graph language').selectOption('hi')
  await expect(page.locator('.netdetails')).toContainText(
    '\u092a\u0943\u0937\u094d\u0920 1',
  )
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth + 1,
    ),
  ).toBeTruthy()
  await page.locator('.netdetails a').first().click()
  await expect(page).toHaveURL(/page=1/)
  await expect(page.locator('.extracted-body')).toContainText('Alice Smith')
})

test('editorial workspace, privacy, versions and collection', async ({
  page,
}, testInfo) => {
  test.setTimeout(150000)
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text().slice(0, 120))
  })
  const review = async (name) => {
    await page.evaluate(() => document.fonts.ready)
    if (name === 'graph')
      await page.locator('.netmap canvas').first().waitFor({ state: 'visible' })
    expect(
      await page.evaluate(
        () =>
          document.body.scrollWidth <= innerWidth &&
          [...document.images].every((i) => i.naturalWidth > 0),
      ),
    ).toBeTruthy()
    if (process.env.DOCUMIND_REVIEW)
      await page.screenshot({
        path:
          '../backend/.cache/' + testInfo.project.name + '-' + name + '.png',
        fullPage: true,
      })
  }
  await page.goto('/login')
  await page.getByRole('button', { name: 'Show Password' }).click()
  await expect(page.getByLabel('Password', { exact: true })).toHaveAttribute(
    'type',
    'text',
  )
  await page.getByRole('button', { name: 'Hide Password' }).click()
  await page.getByLabel('Remember me').check()
  await review('login')
  await page.getByText('Forgot password?').click()
  await expect(page.locator('code')).toContainText('recover')
  await account(page)
  await page.goto('/upload')
  await page
    .getByLabel('Choose files')
    .setInputFiles(
      word(
        'Field notes.docx',
        'Project Atlas uses Python. Contact alex@example.org.',
      ),
    )
  await page.locator('a.file-row').first().click()
  await page.getByText('Privacy & exports').click({ timeout: 60000 })
  const download = page.waitForEvent('download')
  await page.getByText(/Redacted text/).click()
  expect((await download).suggestedFilename()).toEqual('redacted.json')
  await page.locator('.safeguards summary').first().click()
  await page
    .getByLabel('Upload a new version')
    .setInputFiles(word('Revised notes.docx', 'Project Atlas uses PyTorch.'))
  await expect(page.locator('.safeguards')).toContainText(
    'Version history (2)',
    { timeout: 30000 },
  )
  await expect(page.locator('.extracted-body')).toContainText('PyTorch', {
    timeout: 30000,
  })
  await page.getByText('Analyze', { exact: true }).click()
  await page.getByRole('button', { name: 'Collection' }).click()
  await page.getByText(/Additional documents/).click()
  await page.locator('.report-config details input').first().check()
  await page.getByText('Generate summary').click()
  await expect(page.locator('.report-evidence').first()).toBeVisible({
    timeout: 30000,
  })
  await page.goto('/dashboard')
  await expect(page.locator('.donut')).toBeVisible()
  const metric = (label) =>
    page.locator('.metric').filter({ hasText: label }).locator('strong')
  await expect(metric('Documents')).toHaveText('2')
  await expect(metric('Files ready')).toHaveText('2')
  await expect(metric('File types')).toHaveText('1')
  await review('dashboard')
  if (testInfo.project.name === 'desktop') {
    await page.getByLabel('Account menu').click()
    await page.getByText('Preferences', { exact: true }).click()
    await expect(page).toHaveURL(/settings$/)
  }
  await page.goto('/analytics')
  await expect(page.getByText('Processing outcomes')).toBeVisible()
  await expect(
    page
      .locator('.stat-cards section')
      .filter({ hasText: 'Saved files' })
      .locator('h2'),
  ).toHaveText('2')
  await review('analytics')
  await page.goto('/analysis')
  await page
    .getByLabel('Report history')
    .selectOption({ index: 1 }, { timeout: 20000 })
  await expect(page.locator('.report-evidence').first()).toBeVisible()
  await expect(
    page.getByLabel('Report history').locator('option:checked'),
  ).toContainText('Collection')
  await page.goto('/graph')
  await expect(page.locator('.netmap canvas').first()).toBeVisible({
    timeout: 30000,
  })
  await review('graph')
  if (process.env.DOCUMIND_VERIFY_NO_LLM === '1') {
    await page.goto('/chat')
    await expect(page.getByText(/Configure an LLM model/)).toBeVisible()
    await page
      .getByLabel('Question', { exact: true })
      .fill('What technologies were used?')
    await expect(
      page.getByRole('button', { name: 'Send', exact: true }),
    ).toBeDisabled()
    await page.getByText('Open keyword search').click()
    await expect(page).toHaveURL(/search$/)
  }
  expect(errors).toEqual([])
})

test('operator controls and keyboard navigation', async ({
  page,
}, testInfo) => {
  test.skip(!process.env.DOCUMIND_TEMP_OPERATOR, 'Temporary local cluster only')
  await page.goto('/login')
  await page.getByLabel('Email', { exact: true }).fill('operator@example.org')
  await page.keyboard.press('Tab')
  await expect(page.getByLabel('Password', { exact: true })).toBeFocused()
  await page.keyboard.type(process.env.DOCUMIND_TEMP_OPERATOR)
  await page.keyboard.press('Enter')
  await page.getByText('Manage accounts').click({ timeout: 20000 })
  await expect(page).toHaveURL(/admin$/)
  const row = page
    .locator('div.justify-between')
    .filter({ hasText: testInfo.project.name + '@example.org' })
  page.on('dialog', (d) => d.accept())
  await row.getByText('Suspend', { exact: true }).click()
  await row.getByText('Enable', { exact: true }).click()
  await expect(row.getByText('Suspend', { exact: true })).toBeVisible()
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth + 1,
    ),
  ).toBeTruthy()
})
