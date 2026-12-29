import { FileUp, RefreshCw, ShieldCheck } from 'lucide-react'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import type { Account } from '../auth/api'
import { ApiError, type Session } from '../auth/session'
import type { Language } from '../content'
import { Button, Skeleton } from '../ui'
import { type AdminDocument, buildUpload, kinds, limit, readDocuments, uploadDocument } from './api'
import { adminText } from './strings'
import './admin.css'

type Props = { user: Account; session: Session; language: Language }
type Text = (typeof adminText)[Language]
type Inventory = Awaited<ReturnType<typeof readDocuments>>
type Message = 'invalid' | 'invalidPdf' | 'conflict' | 'unavailable'

function denied(error: unknown) {
  return error instanceof ApiError && error.status === 403
}

function message(error: unknown): Message {
  if (error instanceof ApiError) {
    if (error.status === 409) return 'conflict'
    if (error.status === 415 || error.status === 413) return 'invalidPdf'
    if (error.status === 422) return 'invalid'
  }
  return 'unavailable'
}

function Header({ t }: { t: Text }) {
  return (
    <header className="admin-heading">
      <Link to="/account" className="admin-back">
        {t.back}
      </Link>
      <p className="course-code">
        <ShieldCheck size={17} aria-hidden="true" />
        {t.private}
      </p>
      <h1>{t.heading}</h1>
      <p>{t.intro}</p>
    </header>
  )
}

function AccessDenied({ t }: { t: Text }) {
  return (
    <p className="admin-notice error" role="alert">
      {t.denied}
    </p>
  )
}

function Workspace({ t, session }: { t: Text; session: Session }) {
  const [offset, setOffset] = useState(0)
  const [reload, setReload] = useState(0)
  const [rows, setRows] = useState<Inventory>()
  const [loading, setLoading] = useState(true)
  const [listFailed, setListFailed] = useState(false)
  const [forbidden, setForbidden] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState<AdminDocument>()
  const [failure, setFailure] = useState<Message>()
  const [revision, setRevision] = useState<AdminDocument>()
  const controller = useRef<AbortController>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  // biome-ignore lint/correctness/useExhaustiveDependencies: Reload explicitly rechecks the same page.
  useEffect(() => {
    if (forbidden) return
    const ac = new AbortController()
    setLoading(true)
    setListFailed(false)
    void readDocuments(session, offset, ac.signal)
      .then((page) => {
        if (!ac.signal.aborted) setRows(page)
      })
      .catch((error: unknown) => {
        if (ac.signal.aborted) return
        setRows(undefined)
        if (denied(error)) {
          setSaved(undefined)
          setForbidden(true)
        } else setListFailed(true)
      })
      .finally(() => {
        if (!ac.signal.aborted) setLoading(false)
      })
    return () => ac.abort()
  }, [session, offset, reload, forbidden])
  useEffect(() => () => controller.current?.abort(), [])
  useEffect(() => {
    if (forbidden) controller.current?.abort()
  }, [forbidden])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (controller.current || forbidden || !rows) return
    const form = event.currentTarget
    setFailure(undefined)
    setSaved(undefined)
    const ac = new AbortController()
    controller.current = ac
    try {
      const data = buildUpload(new FormData(form), revision)
      setSaving(true)
      const draft = await uploadDocument(session, data, ac.signal)
      if (ac.signal.aborted) return
      form.reset()
      setRevision(undefined)
      setSaved(draft)
      setOffset(0)
      setReload((n) => n + 1)
    } catch (error) {
      if (ac.signal.aborted) return
      if (denied(error)) {
        setRows(undefined)
        setForbidden(true)
      } else setFailure(message(error))
    } finally {
      if (controller.current === ac) controller.current = null
      if (!ac.signal.aborted) setSaving(false)
    }
  }

  if (forbidden) return <AccessDenied t={t} />
  return (
    <div className="admin-grid">
      <section className="admin-card" aria-labelledby="intake-heading">
        <h2 id="intake-heading">
          <FileUp size={21} aria-hidden="true" />
          {revision ? t.revisionForm : t.form}
        </h2>
        {saved && (
          <div className="admin-notice success" role="status">
            <strong>
              {saved.title} · {t.version} {saved.revision}
            </strong>
            <p>{t.success}</p>
          </div>
        )}
        {failure && (
          <p className="admin-notice error" role="alert">
            {t[failure]}
          </p>
        )}
        <form onSubmit={submit}>
          <fieldset disabled={saving || !rows} className="admin-fields">
            {revision ? (
              <div className="admin-revision">
                <strong>{revision.title}</strong>
                <p>{t[revision.kind]}</p>
                <Button tone="secondary" onClick={() => setRevision(undefined)}>
                  {t.cancelRevision}
                </Button>
              </div>
            ) : (
              <>
                <label>
                  {t.kind}
                  <select name="kind" defaultValue="exam">
                    {kinds.map((kind) => (
                      <option value={kind} key={kind}>
                        {t[kind]}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  {t.title}
                  <input
                    name="title"
                    maxLength={240}
                    required
                    aria-describedby="admin-title-hint"
                  />
                </label>
                <p className="admin-hint" id="admin-title-hint">
                  {t.example}
                </p>
              </>
            )}
            <label>
              {t.rights}
              <input
                name="rights"
                minLength={12}
                maxLength={1000}
                required
                aria-describedby="admin-rights-hint"
              />
            </label>
            <p className="admin-hint" id="admin-rights-hint">
              {t.rightsHint}
            </p>
            <label>
              {t.source}
              <input name="source_url" type="url" maxLength={2048} />
            </label>
            <label>
              {t.pdf}
              <input
                name="file"
                type="file"
                accept=".pdf,application/pdf"
                required
                ref={fileInput}
                aria-describedby="admin-file-hint"
              />
            </label>
            <p className="admin-hint" id="admin-file-hint">
              {t.limit}
            </p>
            <Button tone="primary" type="submit">
              {saving ? t.pending : t.submit}
            </Button>
          </fieldset>
        </form>
      </section>
      <section className="admin-card" aria-labelledby="uploads-heading" aria-busy={loading}>
        <div className="admin-list-header">
          <h2 id="uploads-heading">{t.history}</h2>
          <Button
            tone="secondary"
            disabled={loading || saving}
            onClick={() => setReload((n) => n + 1)}
          >
            <RefreshCw size={16} aria-hidden="true" />
            {t.refresh}
          </Button>
        </div>
        {loading && <Skeleton label={t.loading} />}
        {listFailed && (
          <p className="admin-notice error" role="alert">
            {t.listError}
          </p>
        )}
        {!loading &&
          rows &&
          (rows.items.length ? (
            <ul className="admin-rows">
              {rows.items.map((item) => (
                <li key={item.id}>
                  <div>
                    <h3>{item.title}</h3>
                    <p>
                      {t[item.kind]} · {t.version} {item.revision}
                    </p>
                    <p className="admin-status">
                      {t.review}: {t[item.review_status]} · {t.visibility}:{' '}
                      {t[item.publication_status]}
                    </p>
                  </div>
                  <Button
                    tone="secondary"
                    disabled={saving}
                    onClick={() => {
                      setRevision(item)
                      setFailure(undefined)
                      setSaved(undefined)
                      fileInput.current?.focus()
                    }}
                  >
                    {t.addRevision}
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <p>{t.empty}</p>
          ))}
        {(offset > 0 || rows?.more) && (
          <div className="admin-pages">
            <Button
              tone="secondary"
              disabled={loading || saving || offset === 0}
              onClick={() => setOffset((value) => Math.max(0, value - limit))}
            >
              {t.previous}
            </Button>
            <Button
              tone="secondary"
              disabled={loading || saving || !rows?.more || offset >= 100000}
              onClick={() => setOffset((value) => value + limit)}
            >
              {t.next}
            </Button>
          </div>
        )}
      </section>
    </div>
  )
}

export default function AdminPage({ user, session, language }: Props) {
  const t = adminText[language]
  return (
    <main id="main" className="admin-page">
      <div className="wrap">
        <Header t={t} />
        {user.roles.includes('admin') ? (
          <Workspace t={t} session={session} />
        ) : (
          <AccessDenied t={t} />
        )}
      </div>
    </main>
  )
}
