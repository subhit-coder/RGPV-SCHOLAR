import { AxeBuilder } from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { address, credentials, email, fixture, hash, password, submit } from './authFixture'

test('a delivery restriction keeps the student on registration instead of waiting for mail', async ({
  page,
}) => {
  const { options, calls } = await fixture(page)
  options.deliveryRestricted = true
  await page.goto('/register')
  await credentials(page)
  await page.locator('#confirmation').fill(password)
  await submit(page)
  await expect(page.getByRole('alert')).toContainText('cannot send to this address')
  await expect(page).toHaveURL(/register$/)
  await expect(page.getByText(/check your inbox/)).toHaveCount(0)
  expect(calls).toEqual(['register'])
})

test('sign up, reject mismatch and foreign link, confirm original project link', async ({
  page,
}) => {
  const { calls } = await fixture(page)
  await page.goto('/')
  await page.getByRole('link', { name: 'Get started' }).click()
  await credentials(page)
  await page.locator('#confirmation').fill('abc')
  await submit(page)
  await expect(page.getByRole('alert')).toContainText('match')
  expect(calls).toEqual([])
  await page.locator('#confirmation').fill(password)
  await submit(page)
  await expect(page).toHaveURL(/verify-email$/)
  await expect(page.getByRole('status')).toContainText('inbox')
  await expect(page.locator('#email')).toHaveValue(email)
  await page
    .locator('#proof')
    .fill(`https://other.supabase.co/auth/v1/verify?token=${hash}&type=signup`)
  await submit(page)
  await expect(page.getByRole('alert')).toContainText('unused')
  expect(calls).not.toContain('verify')
  await page.locator('#email').clear()
  await page
    .locator('#proof')
    .fill(`${address}?token=${hash}&type=signup&redirect_to=http://localhost:3000`)
  await submit(page)
  await expect(page).toHaveURL(/account$/)
  await expect(page.getByText(/Account access/)).toContainText('Student')
  expect(calls).toEqual(['register', 'email-link', 'email-link', 'verify', 'me'])
})

test('password recovery uses an OTP, confirms locally and returns to login', async ({ page }) => {
  const { calls } = await fixture(page)
  await page.goto('/login')
  await page.getByRole('link', { name: 'Forgot password?' }).click()
  // The login form also has #email; wait for the recovery route before filling it.
  await expect(page).toHaveURL(/forgot-password$/)
  await expect(page.getByRole('heading', { name: 'Forgot your password?' })).toBeVisible()
  await page.locator('#email').fill(email)
  await submit(page)
  await expect(page).toHaveURL(/reset-password$/)
  await expect(page.locator('#email')).toHaveValue(email)
  await page.locator('#proof').fill('123456')
  await page.locator('#email').clear()
  await submit(page)
  await expect(page.getByRole('alert')).toContainText('valid email')
  expect(calls).toEqual(['forgot-password'])
  await page.locator('#email').fill(email)
  await page.locator('#password').fill(password)
  await page.locator('#confirmation').fill(password)
  await submit(page)
  await expect(page).toHaveURL(/login$/)
  await expect(page.getByRole('status')).toContainText('Password updated')
  expect(calls).toEqual(['forgot-password', 'reset-password'])
})

test('a delayed recovery email does not redirect after leaving that form', async ({ page }) => {
  const { calls, deferred } = await fixture(page)
  let finish: () => void = () => {}
  deferred.recovery = new Promise<void>((resolve) => {
    finish = resolve
  })
  try {
    await page.goto('/forgot-password')
    await expect(page.getByRole('heading', { name: 'Forgot your password?' })).toBeVisible()
    await page.locator('#email').fill(email)
    await submit(page)
    await expect.poll(() => calls.includes('forgot-password')).toBe(true)
    await page.getByRole('link', { name: 'Back to sign in' }).click()
    await expect(page).toHaveURL(/login$/)
    const response = page.waitForResponse(
      (result) =>
        new URL(result.url()).pathname === '/v1/auth/forgot-password' && result.status() === 202,
    )
    finish()
    await response
    await page.evaluate(
      () =>
        new Promise<void>((resolve) => {
          requestAnimationFrame(() => requestAnimationFrame(() => resolve()))
        }),
    )
    await expect(page).toHaveURL(/login$/)
    expect(calls).toEqual(['forgot-password'])
  } finally {
    finish()
  }
})

test('login, reload with HttpOnly cookie, logout and reject a fresh protected entry', async ({
  page,
}) => {
  const { calls } = await fixture(page)
  await page.goto('/login')
  await credentials(page)
  await page.getByRole('button', { name: 'Show Password', exact: true }).click()
  await expect(page.locator('#password')).toHaveAttribute('type', 'text')
  await submit(page)
  await expect(page).toHaveURL(/account$/)
  await expect(page.getByText('Test reader')).toBeVisible()
  expect(
    await page.evaluate(() =>
      JSON.stringify([localStorage, sessionStorage, history.state, document.cookie]),
    ),
  ).not.toMatch(/only-in-memory|rgpv_refresh|reader@|OnlyForBrowserFixtures/)
  const refresh = (await page.context().cookies()).find((c) => c.name === 'rgpv_refresh')
  expect(refresh?.httpOnly).toBe(true)
  await page.reload()
  await expect(page.getByText('Test reader')).toBeVisible()
  expect(calls).toEqual(['login', 'me', 'refresh', 'me'])
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL(/login$/)
  await expect(page.getByRole('status')).toContainText('signed out')
  await page.goto('/account')
  await expect(page).toHaveURL(/login$/)
  await expect(page.getByText('Test reader')).toHaveCount(0)
})

test('login errors, profile outage and failed logout do not display false success', async ({
  page,
}) => {
  const { options } = await fixture(page)
  options.login = 401
  await page.goto('/login')
  await credentials(page)
  await submit(page)
  await expect(page.getByRole('alert')).toContainText('Check your email')
  await expect(page.locator('body')).not.toContainText('private provider failure')
  options.login = 429
  await submit(page)
  await expect(page.getByRole('alert')).toContainText('Too many attempts')
  options.login = 200
  options.me = 503
  await submit(page)
  await expect(page.getByRole('heading', { level: 1 })).toContainText('confirm your session')
  await expect(page.getByText('Test reader')).toHaveCount(0)
  options.me = 200
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByText('Test reader')).toBeVisible()
  options.logout = 503
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('alert')).toContainText('Sign-out')
  options.logout = 204
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL(/login$/)
})

test('signing out clears the account in another tab', async ({ page }) => {
  await fixture(page)
  await page.goto('/login')
  await credentials(page)
  await submit(page)
  await expect(page).toHaveURL(/account$/)
  const second = await page.context().newPage()
  await second.goto('/account')
  await expect(second.getByText('Test reader')).toBeVisible()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(second).toHaveURL(/login$/)
  await expect(second.getByText('Test reader')).toHaveCount(0)
})

test('auth forms fit on phones and pass selected automated accessibility rules', async ({
  page,
}) => {
  await fixture(page)
  await page.setViewportSize({ width: 320, height: 730 })
  for (const path of [
    '/login',
    '/register',
    '/forgot-password',
    '/reset-password',
    '/verify-email',
  ]) {
    await page.goto(path)
    if (path === '/forgot-password') {
      await page.getByRole('combobox').selectOption('hi')
      await page.locator('.theme').click()
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
    const { violations } = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
      .analyze()
    expect(
      violations.map((v) => [v.id, v.nodes.map((n) => n.target)]),
      path,
    ).toEqual([])
  }
})
