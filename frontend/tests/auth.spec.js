import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import process from 'node:process'

test('account routes require a login', async ({ page }) => {
  for (const path of ['/profile', '/dashboard']) {
    await page.goto(path)
    await expect(page).toHaveURL(/\/login$/)
    await expect(
      page.getByRole('heading', { name: 'Welcome back' }),
    ).toBeVisible()
  }
})

test('register, restore, edit, rotate password, logout and log back in', async ({
  page,
  context,
}) => {
  test.skip(
    !process.env.DOCUMIND_BROWSER_URL,
    'Use the disposable PostgreSQL browser runner for account writes',
  )
  test.setTimeout(60000)
  const email = randomUUID() + '@example.com'
  const password = randomUUID()
  const next = randomUUID()
  const button = (name) => page.getByRole('button', { name, exact: true })
  const field = (name) => page.getByLabel(name, { exact: true })
  await page.goto('/register')
  await field('Full name').fill('Test Reader')
  await field('Email').fill(email)
  await field('Password').fill(password)
  await field('Confirm password').fill(next)
  await button('Create account').click()
  await expect(page.getByRole('alert')).toHaveText('Passwords do not match.')
  await field('Confirm password').fill(password)
  await button('Create account').click()
  await expect(page).toHaveURL(/\/dashboard$/)
  await expect(
    page.getByRole('heading', { name: 'Welcome, Test Reader' }),
  ).toBeVisible()
  expect(
    (await context.cookies()).some(
      (c) =>
        c.name === 'documind_access' && c.httpOnly && c.sameSite === 'Strict',
    ),
  ).toBe(true)
  expect(
    await page.evaluate(
      () =>
        [...Object.keys(localStorage), ...Object.keys(sessionStorage)].length,
    ),
  ).toBe(0)
  await page.reload()
  await page.getByLabel('Open profile').click()
  await expect(field('Email')).toHaveValue(email)
  expect(
    await page.evaluate(() => document.body.scrollWidth <= innerWidth),
  ).toBe(true)
  await field('Full name').fill('Updated Reader')
  await field('Current password').first().fill(password)
  await button('Save changes').click()
  await expect(
    page.getByRole('heading', { name: 'Updated Reader' }),
  ).toBeVisible()
  const sibling = await context.newPage()
  await sibling.goto('/profile')
  await expect(
    sibling.getByText('Your profile', { exact: true }).last(),
  ).toBeVisible()
  await field('Current password').last().fill(password)
  await field('New password').fill(next)
  await field('Confirm new password').fill(next)
  await button('Update password').click()
  await expect(page.getByText(/Password changed/)).toBeVisible()
  await button('Log out').click()
  await expect(page).toHaveURL(/\/login$/)
  await expect(sibling).toHaveURL(/\/login$/)
  await sibling.close()
  expect(
    (await context.cookies()).some((c) => c.name === 'documind_access'),
  ).toBe(false)
  await page.goto('/profile')
  await expect(page).toHaveURL(/\/login$/)
  await field('Email').fill(email)
  await field('Password').fill(password)
  await button('Log in').click()
  await expect(page.getByRole('alert')).toHaveText(
    'Incorrect email or password.',
  )
  await field('Password').fill(next)
  await button('Log in').click()
  await expect(page).toHaveURL(/\/dashboard$/)
  await expect(
    page.getByRole('heading', { name: 'Welcome, Updated Reader' }),
  ).toBeVisible()
  await expect(
    page.locator('.metric').filter({ hasText: 'Documents' }).locator('strong'),
  ).toHaveText('0')
  await page.goto('/analytics')
  await expect(
    page
      .locator('.stat-cards section')
      .filter({ hasText: 'Saved files' })
      .locator('h2'),
  ).toHaveText('0')
})
