import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  LoaderCircle,
  LockKeyhole,
  LogOut,
  Mail,
  ShieldCheck,
} from 'lucide-react'
import { type FormEvent, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'
import { adminText } from '../admin/strings'
import { Button, Skeleton } from '../ui'
import { AuthError, emailProof, sendEmail } from './api'
import type { Session } from './session'
import { type AuthText, authText, type Screen } from './strings'
import './auth.css'

type Props = { t: AuthText; session: Session }
type FormScreen = Exclude<Screen, '/account'>
type Flash = 'afterLogout' | 'afterReset'
type Pending = { path: FormScreen; email: string }
type Field = 'email' | 'password' | 'confirmation' | 'proof'
type Validation = { key: keyof AuthText; field?: Field }

function Secret({
  id,
  label,
  mode,
  t,
  error,
}: {
  id: Exclude<Field, 'email'>
  label: string
  mode: 'current-password' | 'new-password' | 'one-time-code'
  t: AuthText
  error?: boolean
}) {
  const [visible, show] = useState(false)
  const code = mode === 'one-time-code'
  const Icon = code ? KeyRound : LockKeyhole
  return (
    <div>
      <label htmlFor={id}>{label}</label>
      <div className="auth-field">
        <Icon size={18} aria-hidden="true" />
        <input
          name={id}
          id={id}
          type={visible ? 'text' : 'password'}
          autoComplete={mode}
          placeholder={code ? t.proofHint : '••••••••••••'}
          required
          maxLength={code ? 4096 : 512}
          spellCheck={false}
          autoCapitalize="none"
          aria-invalid={error || undefined}
          aria-describedby={error ? 'auth-error' : undefined}
        />
        {!code && (
          <Button
            tone="icon"
            aria-label={`${visible ? t.hide : t.show} ${label}`}
            onClick={() => show(!visible)}
          >
            {visible ? <EyeOff size={19} /> : <Eye size={19} />}
          </Button>
        )}
      </div>
    </div>
  )
}

function AuthForm({
  t,
  session,
  screen,
  pending,
  onSent,
  onReset,
  notice,
}: Props & {
  screen: FormScreen
  pending?: Pending
  onSent: (pending: Pending) => void
  onReset: () => void
  notice?: Flash
}) {
  const login = screen === '/login'
  const register = screen === '/register'
  const forgot = screen === '/forgot-password'
  const verify = screen === '/verify-email'
  const reset = screen === '/reset-password'
  const proof = verify || reset
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<Validation>()
  const working = useRef(false)
  const mounted = useRef(false)
  const form = useRef<HTMLFormElement>(null)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])
  useEffect(() => {
    if (!error || busy) return
    if (error.field) form.current?.querySelector<HTMLInputElement>(`#${error.field}`)?.focus()
    else document.getElementById('auth-error')?.focus()
  }, [error, busy])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (working.current) return
    const node = event.currentTarget
    const data = new FormData(node)
    const email = String(data.get('email') || '').trim()
    const password = String(data.get('password') || '')
    const rawProof = String(data.get('proof') || '')
    const size = Array.from(password).length
    const emailField = node.querySelector<HTMLInputElement>('#email')
    const needsEmail = !proof || /^[0-9]+$/.test(rawProof.trim())
    if (
      needsEmail &&
      (!email || !emailField?.validity.valid || !email.split('@')[1]?.includes('.'))
    ) {
      setError({ key: 'invalidEmail', field: 'email' })
      return
    }
    if (proof && !rawProof.trim()) {
      setError({ key: 'invalidProof', field: 'proof' })
      return
    }
    if ((login && (!size || size > 256)) || ((register || reset) && (size < 12 || size > 256))) {
      setError({ key: login ? 'invalidForm' : 'minimum', field: 'password' })
      return
    }
    if ((register || reset) && password !== data.get('confirmation')) {
      setError({ key: 'match', field: 'confirmation' })
      return
    }
    working.current = true
    setBusy(true)
    setError(undefined)
    try {
      if (login) await session.login(email, password)
      else if (register || forgot) {
        await sendEmail(email, register ? password : undefined)
        if (mounted.current) onSent({ path: register ? '/verify-email' : '/reset-password', email })
      } else {
        const evidence = await emailProof(rawProof, email, verify ? 'signup' : 'recovery')
        if (!mounted.current) return
        if (verify) await session.verify(evidence)
        else {
          await session.changePassword(evidence, password)
          if (mounted.current) onReset()
        }
      }
    } catch (err) {
      if (!mounted.current) return
      const key = err instanceof AuthError ? err.reason : 'offline'
      setError({ key, field: key === 'invalidProof' ? 'proof' : undefined })
    } finally {
      working.current = false
      if (mounted.current) setBusy(false)
    }
  }

  const action = login
    ? t.login
    : register
      ? t.register
      : forgot
        ? t.send
        : verify
          ? t.verify
          : t.update
  return (
    <>
      <h1>{t[screen]}</h1>
      <p className="auth-intro">
        {login ? t.loginIntro : register ? t.registerIntro : forgot ? t.forgotIntro : t.proofHelp}
      </p>
      {pending && (
        <p className="auth-note" role="status">
          {t.sent}
        </p>
      )}
      {notice && login && !error && (
        <p className="auth-note" role="status">
          {t[notice]}
        </p>
      )}
      <form ref={form} onSubmit={submit} noValidate method="post" aria-busy={busy}>
        <fieldset disabled={busy} className="grid gap-4">
          <div>
            <label htmlFor="email">{proof ? t.codeEmail : t.email}</label>
            <div className="auth-field">
              <Mail size={18} aria-hidden="true" />
              <input
                id="email"
                type="email"
                name="email"
                placeholder="you@example.com"
                defaultValue={pending?.email}
                required={!proof}
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                maxLength={254}
                aria-invalid={error?.field === 'email' || undefined}
                aria-describedby={error?.field === 'email' ? 'auth-error' : undefined}
              />
            </div>
          </div>
          {proof && (
            <Secret
              t={t}
              id="proof"
              mode="one-time-code"
              label={t.link}
              error={error?.field === 'proof'}
            />
          )}
          {!forgot && !verify && (
            <div className="relative">
              <Secret
                t={t}
                id="password"
                mode={login ? 'current-password' : 'new-password'}
                label={reset ? t.newPassword : t.password}
                error={error?.field === 'password'}
              />
              {login && (
                <Link className="forgot-link" to="/forgot-password">
                  {t.forgot}
                </Link>
              )}
              {!login && <p className="hint">{reset ? t.different : t.minimum}</p>}
            </div>
          )}
          {(register || reset) && (
            <Secret
              t={t}
              id="confirmation"
              mode="new-password"
              label={register ? t.confirm : t.confirmNew}
              error={error?.field === 'confirmation'}
            />
          )}
        </fieldset>
        {error && (
          <p className="auth-error" id="auth-error" role="alert" tabIndex={-1}>
            {t[error.key]}
          </p>
        )}
        <Button type="submit" className="w-full mt-5" disabled={busy}>
          {busy ? (
            <>
              <LoaderCircle size={19} className="animate-spin" />
              {t.busy}
            </>
          ) : (
            <>
              {action}
              <ArrowRight size={18} />
            </>
          )}
        </Button>
      </form>
      {(login || register) && (
        <p className="auth-alt">
          {login ? t.noAccount : t.haveAccount}{' '}
          <Link to={login ? '/register' : '/login'}>{login ? t.register : t.login}</Link>
        </p>
      )}
      <div className="auth-links">
        {(register || login) && <Link to="/verify-email">{t.resumeVerify}</Link>}
        {forgot && <Link to="/reset-password">{t.resumeReset}</Link>}
        {proof && <Link to={verify ? '/register' : '/forgot-password'}>{t.changeEmail}</Link>}
        {!login && !register && (
          <Link to="/login">
            <ArrowLeft size={15} />
            {t.back}
          </Link>
        )}
      </div>
    </>
  )
}

function AccountPanel({ t, session, signedOut }: Props & { signedOut: () => void }) {
  const view = useSyncExternalStore(session.subscribe, session.read)
  const [pending, setPending] = useState(false)
  const [failed, setFailed] = useState(false)
  const logout = async () => {
    if (pending) return
    setPending(true)
    try {
      await session.logout()
      signedOut()
    } catch {
      setFailed(true)
      setPending(false)
    }
  }
  return (
    <>
      {view.state === 'active' && (
        <>
          <CheckCircle2 size={44} className="accent mb-4" aria-hidden="true" />
          <h1>{t.active}</h1>
          <p className="auth-intro">{t.activeNote}</p>
          <div className="auth-note">
            {view.user.display_name && (
              <strong className="block mb-2">{view.user.display_name}</strong>
            )}
            {t.roles} · {view.user.roles.map((role) => t[role]).join(', ')}
          </div>
          {!pending && (
            <Link className="button primary w-full" to="/dashboard">
              {t.openDashboard}
              <ArrowRight size={18} />
            </Link>
          )}
          {!pending && view.user.roles.includes('admin') && (
            <Link className="button secondary w-full mt-3" to="/admin">
              {adminText[t === authText.hi ? 'hi' : 'en'].heading}
              <ArrowRight size={18} />
            </Link>
          )}
        </>
      )}
      {view.state === 'error' && (
        <>
          <h1>{t.unverified}</h1>
          <p className="auth-error" role="alert">
            {failed ? t.logoutFailed : t[view.reason]}
          </p>
          <Button className="w-full mt-4" onClick={() => void session.restore()} disabled={pending}>
            {t.retry}
          </Button>
        </>
      )}
      <Button className="w-full mt-4" disabled={pending} tone="secondary" onClick={logout}>
        <LogOut size={18} />
        {pending ? t.busy : t.logout}
      </Button>
    </>
  )
}

export function AuthScreen({ t, session, screen }: Props & { screen: Screen }) {
  const nav = useNavigate()
  const [pending, setPending] = useState<Pending>()
  const [flash, setFlash] = useState<Flash>()
  const view = useSyncExternalStore(session.subscribe, session.read)
  const recovery = screen === '/reset-password' || screen === '/forgot-password'
  const verify = screen === '/verify-email'
  const title = verify ? t.verifyTitle : recovery ? t.recoveryTitle : t.helpTitle
  const caption = verify ? t.verifyBody : recovery ? t.recoveryBody : t.helpBody
  function finish(message: Flash) {
    setPending(undefined)
    setFlash(message)
    nav('/login', { replace: true })
  }
  useEffect(() => {
    if (screen !== '/login') setFlash(undefined)
    // The router may commit the screen change after the submission state update.
    setPending((previous) => (previous?.path === screen ? previous : undefined))
  }, [screen])
  if (view.state === 'guest' && screen === '/account') return <Navigate replace to="/login" />
  if ((view.state === 'active' || view.state === 'error') && screen !== '/account' && !recovery)
    return <Navigate replace to="/account" />
  return (
    <main id="main" className="auth-page">
      <div className="auth-card">
        <aside className="auth-art">
          <div className="auth-mascot">
            <img src="/scholar.png" alt="" width={1402} height={1122} />
          </div>
          <h2>{title}</h2>
          <p>{caption}</p>
        </aside>
        <div className="auth-form" key={screen}>
          {view.state === 'checking' && !recovery ? (
            <Skeleton label={t.checking} />
          ) : screen === '/account' ? (
            <AccountPanel session={session} t={t} signedOut={() => finish('afterLogout')} />
          ) : (
            <AuthForm
              session={session}
              screen={screen}
              t={t}
              pending={screen === pending?.path ? pending : undefined}
              onSent={(next) => {
                setPending(next)
                nav(next.path)
              }}
              notice={flash}
              onReset={() => finish('afterReset')}
            />
  …1397 tokens truncated…) {
    return this.authorized(`pyq/${mode}`, 'GET', signal, params)
  }

  adminDocuments(signal: AbortSignal, params?: URLSearchParams, body?: FormData) {
    return this.authorized('admin/documents', body ? 'POST' : 'GET', signal, params, body)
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
            (path === 'conversations' || path === 'uploads/images' || path === 'admin/documents')
          ? 201
          : 200
    const data: unknown =
      response.status === expected && expected !== 204 ? await response.json() : null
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
