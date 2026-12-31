import { expect, test } from '@playwright/test'

test('shows rate limit guidance without losing text', async ({ page }) => {
  await page.goto('/inspector')
  await page.route('**/api/v1/text/stats', (route) =>
    route.fulfill({
      status: 429,
      headers: { 'Retry-After': '12' },
      json: { code: 'rate_limited' },
    }),
  )
  await page.getByLabel('Your text').fill('Keep this')
  await page.getByRole('button', { name: 'Inspect text' }).click()
  await expect(page.getByRole('alert')).toContainText('12 seconds')
  await expect(page.getByLabel('Your text')).toHaveValue('Keep this')
})

test('measures bilingual text through the live API', async ({ page }) => {
  await page.goto('/inspector')
  await expect(page.getByText('API connected').first()).toBeAttached()
  expect(
    await page.evaluate(() => document.body.scrollWidth <= innerWidth),
  ).toBe(true)
  const input = page.getByLabel('Your text')
  const inspect = page.getByRole('button', { name: 'Inspect text' })
  await expect(inspect).toBeDisabled()
  const text = 'Hello world\n\nनमस्ते दुनिया'
  await input.fill(text)
  await inspect.click()
  await expect(page.locator('dd')).toHaveText([
    '4',
    String([...text].length),
    '2',
  ])
  await input.fill('changed')
  await expect(page.locator('dd')).toHaveText(['—', '—', '—'])
  await page.getByText('Clear').click()
  await expect(input).toHaveValue('')
  await page.getByLabel('Use dark mode').click()
  await page.reload()
  await expect(page.getByLabel('Use light mode')).toBeVisible()
})

test('preserves input after a connection failure and allows retry', async ({
  page,
}) => {
  await page.goto('/inspector')
  await page.route('**/api/v1/text/stats', (route) => route.abort(), {
    times: 1,
  })
  await page.getByLabel('Your text').fill('Retry')
  const inspect = page.getByText('Inspect text', { exact: true })
  await inspect.click()
  await expect(page.getByRole('alert')).toBeVisible()
  await expect(page.getByLabel('Your text')).toHaveValue('Retry')
  await inspect.click()
  await expect(page.locator('dd')).toHaveText(['1', '5', '1'])
})
