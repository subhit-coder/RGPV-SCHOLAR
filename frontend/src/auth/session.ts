import { apiOrigin } from '../origin'
import {
  type Account,
  AuthError,
  account,
  type Failure,
  grant,
  type Proof,
  reset,
  revoke,
} from './api'

export class ApiError extends Error {
  constructor(public readonly status: number) {
    super('Request failed')
  }
}

type CatalogPath = 'branches' | 'semesters' | 'subjects' | 'versions' | `versions/${string}`
type ChatPath = 'chat' | 'conversations' | `conversations/${string}`
type Method = 'GET' | 'POST' | 'PATCH' | 'DELETE'

type Snapshot =
  | { state: 'guest' | 'checking' }
  | { state: 'active'; user: Account }
  | { state: 'error'; reason: Failure }
const hint = 'scholar-session-active'
function hasHint() {
  try {
    return localStorage.getItem(hint) === 'yes'
  } catch {
    return false
  }
}
function remember(active: boolean) {
  try {
    if (active) localStorage.setItem(hint, 'yes')
    else localStorage.removeItem(hint)
  } catch {
    /* The protected route can still request a cookie refresh. */
  }
}

// Serialize writes to the rotating cookie across same-origin tabs where supported.
function locked<T>(work: () => Promise<T>): Promise<T> {
  return navigator.locks ? navigator.locks.request('scholar-auth-cookie', work) : work()
}

export class Session {
  private token = ''
  private expiresAt = 0
  private snapshot: Snapshot
  constructor(protectedEntry = false) {
    this.snapshot = protectedEntry || hasHint() ? { state: 'checking' } : { state: 'guest' }
  }
  private listeners = new Set<() => void>()
  private channel?: BroadcastChannel
  private renewal?: Promise<void>
  private timer?: number
  private generation = 0

  read = () => this.snapshot
  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }
  private emit(value: Snapshot) {
    this.snapshot = value
    for (const listener of this.listeners) listener()
  }

  start() {
    if (typeof BroadcastChannel !== 'undefined') {
      const channel = new BroadcastChannel('scholar-auth')
      this.channel = channel
      channel.onmessage = ({ data }) => {
        if (data === 'logout' || data === 'login') {
          this.clear()
          if (data === 'login') void this.restore()
        }
      }
    }
    const resume = () => {
      if (this.snapshot.state === 'active' && Date.now() >= this.expiresAt - 30000)
        void this.restore()
    }
    window.addEventListener('pageshow', resume)
    document.addEventListener('visibilitychange', resume)
    if (this.snapshot.state === 'checking') void this.restore()
    return () => {
      window.removeEventListener('pageshow', resume)
      document.removeEventListener('visibilitychange', resume)
      this.channel?.close()
      this.channel = undefined
      window.clearTimeout(this.timer)
    }
  }

  private clear() {
    ++this.generation
    this.token = ''
    this.expiresAt = 0
    this.renewal = undefined
    window.clearTimeout(this.timer)
    this.emit({ state: 'guest' })
  }

  private end() {
    remember(false)
    this.clear()
    this.channel?.postMessage('logout')
  }

  private async load(op: 'refresh' | 'login' | 'verify', body?: object) {
    const revision = ++this.generation
    window.clearTimeout(this.timer)
    const current = () => revision === this.generation
    let received = false
    try {
      await locked(async () => {
        if (!current()) return
        const credentials = await grant(op, body)
        if (!current()) return
        received = true
        this.token = credentials.access_token
        remember(true)
        this.expiresAt = Date.now() + credentials.expires_in * 1000
        const user = await account(this.token)
        if (!current()) return
        this.emit({ state: 'active', user })
        const margin = Math.min(60000, credentials.expires_in * 200)
        this.timer = window.setTimeout(
          () => void this.restore(),
          Math.max(1000, this.expiresAt - Date.now() - margin),
        )
        if (op !== 'refresh') this.channel?.postMessage('login')
      })
    } catch (error) {
      if (!current()) return
      const reason = error instanceof AuthError ? error.reason : 'offline'
      if (reason === 'expired') {
        this.end()
      } else if (received || op === 'refresh') {
        // No protected content until a successful account lookup. Keep logout possible.
        this.emit({ state: 'error', reason })
      }
      if (op !== 'refresh') throw error
    }
  }

  restore = () => {
    if (this.renewal) return this.renewal
    this.emit({ state: 'checking' })
    const task = this.load('refresh').finally(() => {
      if (this.renewal === task) this.renewal = undefined
    })
    this.renewal = task
    return task
  }
  login = (email: string, password: string) => this.load('login', { email, password })
  verify = (proof: Proof) => this.load('verify', proof)

  catalog(path: CatalogPath, params: URLSearchParams, signal: AbortSignal) {
    return this.authorized(`catalog/${path}`, 'GET', signal, params)
  }

  papers(mode: 'questions' | 'latest' | 'repeats', params: URLSearchParams, signal: AbortSignal) {
    return this.authorized(`pyq/${mode}`, 'GET', signal, params)
  }

  uploadAcademicPdf(body: FormData, signal: AbortSignal) {
    return this.authorized('admin/documents', 'POST', signal, undefined, body)
  }

  review(
    path:
      | `review/documents${string}`
      | `admin/versions/${string}`
      | `admin/documents/${string}`
      | 'admin/versions'
      | 'admin/units'
      | 'admin/topics',
    method: 'GET' | 'POST' | 'PATCH',
    signal: AbortSignal,
    params?: URLSearchParams,
    body?: object,
  ) {
    return this.authorized(path, method, signal, params, body)
  }

  staffSource(id: string, signal: AbortSignal) {
    if (!/^[a-f0-9-]{36}$/i.test(id)) throw new ApiError(422)
    return this.authorized(
      `review/documents/${id}/source`,
      'GET',
      signal,
      undefined,
      undefined,
      true,
    )
  }

  recognize(image: File, signal: AbortSignal) {
    const form = new FormData()
    const type = image.type === 'image/jpeg' ? 'jpg' : image.type === 'image/png' ? 'png' : 'webp'
    form.set('image', image, `question.${type}`)
    return this.authorized('uploads/images', 'POST', signal, undefined, form)
  }

  solveImage(body: object, signal: AbortSignal) {
    return this.authorized('vision/solve', 'POST', signal, undefined, body)
  }

  chat(
    path: ChatPath,
    method: Method,
    signal: AbortSignal,
    params?: URLSearchParams,
    body?: object,
  ) {
    return this.authorized(path, method, signal, params, body)
  }

  private async authorized(
    path: string,
    method: Method,
    signal: AbortSignal,
    params?: URLSearchParams,
    body?: object,
    pdf = false,
  ): Promise<unknown> {
    if (this.snapshot.state !== 'active') throw new ApiError(401)
    const revision = this.generation
    const origin = apiOrigin(import.meta.env.VITE_API_ORIGIN)
    const query = params?.size ? `?${params}` : ''
    const multipart = body instanceof FormData
    const response = await fetch(`${origin}/v1/${path}${query}`, {
      method,
      body: multipart ? body : body ? JSON.stringify(body) : undefined,
      headers: {
        Authorization: `Bearer ${this.token}`,
        ...(method !== 'GET' ? { 'X-Scholar-Client': 'web' } : {}),
        ...(body && !multipart ? { 'Content-Type': 'application/json' } : {}),
      },
      credentials: 'omit',
      cache: 'no-store',
      redirect: 'error',
      referrerPolicy: 'no-referrer',
      signal,
    })
    const expected =
      method === 'DELETE'
        ? 204
        : method === 'POST' &&
            (path === 'conversations' ||
              path === 'uploads/images' ||
              path === 'admin/documents' ||
              path === 'admin/units' ||
              path === 'admin/topics')
          ? 201
          : 200
    if (
      pdf &&
      response.status === expected &&
      response.headers.get('content-type')?.split(';')[0] !== 'application/pdf'
    )
      throw new ApiError(415)
    const data: unknown =
      response.status === expected && expected !== 204
        ? pdf
          ? await response.blob()
          : await response.json()
        : null
    if (data instanceof Blob && (data.size < 1 || data.size > 6 * 1024 * 1024))
      throw new ApiError(413)
    signal.throwIfAborted()
    // An older response must never clear a newly verified session.
    if (revision !== this.generation) throw new ApiError(401)
    if (response.status === 401) this.end()
    if (response.status !== expected) throw new ApiError(response.status)
    return data
  }

  async logout() {
    ++this.generation
    window.clearTimeout(this.timer)
    try {
      await locked(async () => {
        let token = this.token
        if (!token || this.expiresAt <= Date.now()) token = (await grant('refresh')).access_token
        try {
          await revoke(token)
        } catch (error) {
          if (!(error instanceof AuthError) || error.reason !== 'expired') throw error
          await revoke((await grant('refresh')).access_token)
        }
        this.end()
      })
    } catch (error) {
      if (error instanceof AuthError && error.reason === 'expired') {
        this.end()
        return
      }
      this.emit({ state: 'error', reason: error instanceof AuthError ? error.reason : 'offline' })
      throw error
    }
  }

  async changePassword(proof: Proof, password: string) {
    await locked(async () => {
      await reset(proof, password)
      this.end()
    })
  }
}
