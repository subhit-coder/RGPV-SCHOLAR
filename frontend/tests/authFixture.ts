import { expect, type Page } from '@playwright/test'

const email = 'reader@example.test'
const password = 'OnlyForBrowserFixtures2026'
const address = 'https://synthetic.supabase.co/auth/v1/verify'
const hash = 'example-only-token-1234567890'
const cookie = 'rgpv_refresh=fixture; HttpOnly; Path=/v1/auth; SameSite=Strict'

// Stop every auth operation at the browser boundary. Synthetic inputs never reach a provider.
async function fixture(page: Page, roles = ['student']) {
  const calls: string[] = []
  const options = { login: 200, me: 200, logout: 204, deliveryRestricted: false, otp: false }
  const deferred: { recovery?: Promise<void> } = {}
  await page.context().route('**/v1/auth/**', async (route) => {
    const req = route.request()
    const op = new URL(req.url()).pathname.split('/').pop()
    const headers = {
      'access-control-allow-origin': 'http://127.0.0.1:5173',
      'access-control-allow-credentials': 'true',
      'cache-control': 'no-store',
    }
    if (req.method() === 'OPTIONS')
      return route.fulfill({
        status: 204,
        headers: {
          ...headers,
          'access-control-allow-methods': 'GET, POST',
          'access-control-allow-headers': 'Content-Type, X-Scholar-Client, Authorization',
        },
      })
    if (!op) return route.abort()
    calls.push(op)
    if (req.method() === 'POST') expect(req.headers()['x-scholar-client']).toBe('web')
    const body = req.postDataJSON()
    if (op === 'email-link') return route.fulfill({ headers, json: { verification_url: address } })
    if (op === 'register' || op === 'forgot-password') {
      if (op === 'forgot-password') await deferred.recovery
      expect(body).toEqual(op === 'register' ? { email, password } : { email })
      if (op === 'register' && options.deliveryRestricted) {
        return route.fulfill({
          headers,
          status: 422,
          json: { detail: 'email_delivery_restricted' },
        })
      }
      return route.fulfill({ headers, status: 202, json: { status: 'check_email' } })
    }
    if (op === 'login') {
      expect(body).toEqual({ email, password })
      if (options.login !== 200)
        return route.fulfill({
          headers,
          status: options.login,
          json: { detail: 'private provider failure' },
        })
    }
    if (op === 'verify')
      expect(body).toEqual(options.otp ? { email, token: '001234' } : { token_hash: hash })
    if (op === 'reset-password') {
      expect(body).toEqual({ email, token: '123456', new_password: password })
      return route.fulfill({ headers, status: 204 })
    }
    if (['login', 'refresh', 'verify'].includes(op)) {
      if (op === 'refresh' && !(await req.headerValue('cookie'))?.includes('rgpv_refresh=fixture'))
        return route.fulfill({ headers, status: 401, json: {} })
      return route.fulfill({
        headers: { ...headers, 'set-cookie': cookie },
        json: { access_token: 'only-in-memory', expires_in: 3600, token_type: 'bearer' },
      })
    }
    expect(await req.headerValue('authorization')).toBe('Bearer only-in-memory')
    if (op === 'me')
      return route.fulfill({
        headers,
        status: options.me,
        json: {
          id: 'a4676af5-a2d6-4708-955d-600435459023',
          display_name: 'Test reader',
          language: 'en',
          roles,
        },
      })
    if (op === 'logout')
      return route.fulfill({
        headers:
          options.logout === 204 ? { ...headers, 'set-cookie': `${cookie}; Max-Age=0` } : headers,
        status: options.logout,
      })
    return route.abort()
  })
  return { calls, options, deferred }
}

async function credentials(page: Page) {
  await page.locator('#email').fill(email)
  await page.locator('#password').fill(password)
}
const submit = (page: Page) => page.locator('button[type=submit]').click()

export { address, credentials, email, fixture, hash, password, submit }
