import { apiOrigin } from '../origin'

export type Purpose = 'signup' | 'recovery'
export type Proof = { token_hash: string } | { email: string; token: string }
export type Failure =
  | 'mailRestricted'
  | 'signupUnavailable'
  | 'invalidEmail'
  | 'weakPassword'
  | 'badLogin'
  | 'invalidProof'
  | 'denied'
  | 'rejected'
  | 'limit'
  | 'offline'
  | 'expired'
  | 'invalidForm'
export class AuthError extends Error {
  constructor(public readonly reason: Failure) {
    super(reason)
  }
}

type Operation =
  | 'email-link'
  | 'register'
  | 'verify'
  | 'login'
  | 'forgot-password'
  | 'reset-password'
  | 'me'
  | 'refresh'
  | 'logout'
type RequestOptions = { body?: object; bearer?: string }
export type Account = {
  id: string
  display_name: string | null
  language: string
  roles: ('student' | 'reviewer' | 'admin' | 'uploader')[]
}
export type Credentials = { access_token: string; expires_in: number }

function failure(op: Operation, status: number): Failure {
  if (status === 429) return 'limit'
  if (status === 403) return 'denied'
  if (status === 401) {
    if (op === 'login') return 'badLogin'
    if (op === 'verify' || op === 'reset-password') return 'invalidProof'
    return 'expired'
  }
  if (status === 422) return op === 'reset-password' ? 'rejected' : 'invalidForm'
  return 'offline'
}

async function request(op: Operation, { body, bearer }: RequestOptions = {}): Promise<unknown> {
  const method = op === 'me' || op === 'email-link' ? 'GET' : 'POST'
  try {
    const res = await fetch(`${apiOrigin(import.meta.env.VITE_API_ORIGIN)}/v1/auth/${op}`, {
      method,
      cache: 'no-store',
      credentials: 'include',
      redirect: 'error',
      referrerPolicy: 'no-referrer',
      signal: AbortSignal.timeout(op === 'reset-password' ? 45000 : 22000),
      headers: {
        ...(method === 'POST' ? { 'X-Scholar-Client': 'web' } : {}),
        ...(body ? { 'Content-Type': 'application/json' } : {}),
        ...(bearer ? { Authorization: `Bearer ${bearer}` } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    })
    const expected =
      op === 'logout' || op === 'reset-password'
        ? 204
        : op === 'register' || op === 'forgot-password'
          ? 202
          : 200
    if (op === 'register' && (res.status === 422 || res.status === 503)) {
      const detail = (await res.json().catch(() => null))?.detail
      if (detail === 'email_delivery_restricted') throw new AuthError('mailRestricted')
      if (detail === 'invalid_email') throw new AuthError('invalidEmail')
      if (detail === 'password_requirements') throw new AuthError('weakPassword')
      if (detail === 'signup_unavailable') throw new AuthError('signupUnavailable')
    }
    if (res.status !== expected) throw new AuthError(failure(op, res.status))
    if (expected === 204) return null
    return await res.json()
  } catch (error) {
    if (error instanceof AuthError) throw error
    throw new AuthError('offline')
  }
}

export async function sendEmail(email: string, password?: string) {
  const res = await (password === undefined
    ? request('forgot-password', { body: { email } })
    : request('register', { body: { email, password } }))
  if (typeof res !== 'object' || !res || !('status' in res) || res.status !== 'check_email')
    throw new AuthError('offline')
}

// Never visit a pasted URL or forward its query string, redirect destination or fragment.
export function parseLink(input: string, purpose: Purpose, target: string): Proof {
  try {
    const link = new URL(input)
    const params = link.searchParams
    const tokens = [...params.getAll('token'), ...params.getAll('token_hash')]
    const token = tokens[0]
    if (
      link.protocol === 'https:' &&
      !link.username &&
      !link.password &&
      !link.hash &&
      link.origin + link.pathname === target &&
      link.pathname === '/auth/v1/verify' &&
      params.getAll('type').length === 1 &&
      params.get('type') === purpose &&
      tokens.length === 1 &&
      token &&
      /^[A-Za-z0-9_-]{20,512}$/.test(token)
    ) {
      return { token_hash: token }
    }
  } catch {
    /* Do not surface URL parser errors containing private input. */
  }
  throw new AuthError('invalidProof')
}

export async function emailProof(value: string, email: string, purpose: Purpose): Promise<Proof> {
  const input = value.trim()
  if (/^[0-9]{6,10}$/.test(input) && email) return { token: input, email }
  if (!input.startsWith('https://') || input.length > 4096) throw new AuthError('invalidProof')
  const config = await request('email-link')
  if (
    !config ||
    typeof config !== 'object' ||
    !('verification_url' in config) ||
    typeof config.verification_url !== 'string'
  ) {
    throw new AuthError('offline')
  }
  return parseLink(input, purpose, config.verification_url)
}

export async function grant(
  op: 'login' | 'verify' | 'refresh',
  body?: object,
): Promise<Credentials> {
  const response = (await request(op, { body })) as
    | (Partial<Credentials> & { token_type?: string })
    | null
  if (
    response?.token_type !== 'bearer' ||
    typeof response.access_token !== 'string' ||
    !response.access_token ||
    response.access_token.length > 8192 ||
    typeof response.expires_in !== 'number' ||
    !Number.isSafeInteger(response.expires_in) ||
    response.expires_in <= 0
  )
    throw new AuthError('offline')
  return { access_token: response.access_token, expires_in: response.expires_in }
}
export async function account(bearer: string): Promise<Account> {
  const user = (await request('me', { bearer })) as Account | null
  if (
    !user ||
    typeof user.id !== 'string' ||
    !user.id ||
    !(user.display_name === null || typeof user.display_name === 'string') ||
    typeof user.language !== 'string' ||
    !Array.isArray(user.roles) ||
    !user.roles.length ||
    user.roles.some((role) => !['student', 'reviewer', 'admin', 'uploader'].includes(role))
  )
    throw new AuthError('offline')
  return user
}
export function revoke(bearer: string) {
  return request('logout', { bearer })
}
export function reset(proof: Proof, password: string) {
  return request('reset-password', { body: { ...proof, new_password: password } })
}
