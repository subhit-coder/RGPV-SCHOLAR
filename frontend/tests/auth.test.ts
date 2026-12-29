import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { account, emailProof, grant, parseLink, sendEmail } from '../src/auth/api'
import { Session } from '../src/auth/session'

const endpoint = 'https://project.supabase.co/auth/v1/verify'
test.each([
  [422, 'email_delivery_restricted', 'mailRestricted'],
  [422, 'invalid_email', 'invalidEmail'],
  [422, 'password_requirements', 'weakPassword'],
  [503, 'signup_unavailable', 'signupUnavailable'],
  [422, 'private detail', 'invalidForm'],
] as const)('signup maps %s %s to a safe UI message', async (status, detail, reason) => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ detail }, { status })))
  await expect(sendEmail('reader@example.test', 'synthetic-password')).rejects.toThrow(reason)
})
const hash = 'example_hash-value-12345678901234567890'
const tokens = { access_token: 'synthetic-token', token_type: 'bearer', expires_in: 300 }
const profile = {
  id: 'a4676af5-a2d6-4708-955d-600435459023',
  display_name: null,
  language: 'en',
  roles: ['student'],
}
const json = (data: unknown) => Response.json(data)

beforeEach(() => {
  localStorage.clear()
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

test('a link is parsed locally without fetching its destination or forwarding redirects', async () => {
  const fetcher = vi.fn().mockResolvedValue(json({ verification_url: endpoint }))
  vi.stubGlobal('fetch', fetcher)
  const proof = await emailProof(
    `${endpoint}?token=${hash}&type=recovery&redirect_to=https://example.org`,
    '',
    'recovery',
  )
  expect(proof).toEqual({ token_hash: hash })
  expect(fetcher).toHaveBeenCalledTimes(1)
  expect(fetcher.mock.calls[0]?.[0]).toMatch(/\/v1\/auth\/email-link$/)
})

test.each([
  'wrong',
  'https://project.supabase.co.invalid/auth/v1/verify',
  'https://other.supabase.co/auth/v1/verify',
  'https://name@project.supabase.co/auth/v1/verify',
  'http://project.supabase.co/auth/v1/verify',
  'https://project.supabase.co/verify',
  'https://project.supabase.co:9999/auth/v1/verify',
])('rejects wrong verification endpoint %s', (url) => {
  expect(() => parseLink(`${url}?token=${hash}&type=signup`, 'signup', endpoint)).toThrow(
    'invalidProof',
  )
})

test.each([
  'type=recovery',
  'type=signup&type=recovery',
  'type=signup&token=extra',
  'type=signup&token_hash=extra',
  'type=signup#access_token=fake',
])('rejects conflicting email action %s', (params) => {
  expect(() => parseLink(`${endpoint}?token=${hash}&${params}`, 'signup', endpoint)).toThrow(
    'invalidProof',
  )
})
test('OTP preserves leading zeros, requires a valid length and never needs a link lookup', async () => {
  const fetcher = vi.fn()
  vi.stubGlobal('fetch', fetcher)
  await expect(emailProof(' 001234 ', 'student@example.test', 'signup')).resolves.toEqual({
    token: '001234',
    email: 'student@example.test',
  })
  await expect(emailProof('123', '', 'signup')).rejects.toThrow('invalidProof')
  expect(fetcher).not.toHaveBeenCalled()
})

test.each([401, 403, 422, 429, 503])(
  'safely handles auth rejection %i without leaking provider content',
  async (status) => {
    const fetcher = vi.fn().mockResolvedValue(new Response('private-sentinel', { status }))
    vi.stubGlobal('fetch', fetcher)
    await expect(
      grant('login', { email: 'example@example.test', password: 'only-a-fixture' }),
    ).rejects.toMatchObject({
      reason: (
        {
          401: 'badLogin',
          403: 'denied',
          422: 'invalidForm',
          429: 'limit',
          503: 'offline',
        } as Record<number, string>
      )[status],
    })
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(fetcher.mock.calls[0]?.[1]).toMatchObject({
      method: 'POST',
      credentials: 'include',
      cache: 'no-store',
      redirect: 'error',
      headers: { 'X-Scholar-Client': 'web', 'Content-Type': 'application/json' },
    })
  },
)

test('rejects malformed grant, account roles and signup acknowledgement', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(json({ ...tokens, expires_in: 0 }))
      .mockResolvedValueOnce(json({ ...profile, roles: ['unknown'] }))
      .mockResolvedValueOnce(new Response('{}', { status: 202 })),
  )
  await expect(grant('refresh')).rejects.toThrow('offline')
  await expect(account('test')).rejects.toThrow('offline')
  await expect(sendEmail('student@example.test')).rejects.toThrow('offline')
})

test('one coalesced refresh verifies the profile before storing a public hint', async () => {
  vi.useFakeTimers()
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(json(tokens))
    .mockResolvedValueOnce(json(profile))
    .mockResolvedValueOnce(new Response(null, { status: 401 }))
  vi.stubGlobal('fetch', fetcher)
  const store = new Session()
  const first = store.restore()
  const second = store.restore()
  expect(first).toBe(second)
  await first
  expect(store.read()).toEqual({ state: 'active', user: profile })
  expect(fetcher).toHaveBeenCalledTimes(2)
  expect(JSON.stringify(localStorage)).toBe('{"scholar-session-active":"yes"}')
  await vi.advanceTimersByTimeAsync(240000)
  expect(fetcher).toHaveBeenCalledTimes(3)
  expect(store.read().state).toBe('guest')
  expect(localStorage.length).toBe(0)
})

test('a rejected session does not expose a profile even when a grant succeeds', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(json(tokens))
      .mockResolvedValueOnce(new Response(null, { status: 401 })),
  )
  const store = new Session()
  await expect(store.login('student@example.test', 'synthetic')).rejects.toThrow('expired')
  expect(store.read()).toEqual({ state: 'guest' })
})
