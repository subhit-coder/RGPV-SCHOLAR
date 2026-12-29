import { FileUp, ShieldCheck } from 'lucide-react'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import type { Account } from '../auth/api'
import { ApiError, type Session } from '../auth/session'
import type { Language } from '../content'
import { Button } from '../ui'
import { type AdminDocument, buildUpload, kinds, uploadDocument } from './api'
import { adminText } from './strings'
import './admin.css'

type Props = { user: Account; session: Session; language: Language }
type Message = 'invalid' | 'invalidPdf' | 'conflict' | 'unavailable'

function message(error: unknown): Message {
  if (error instanceof ApiError) {
    if (error.status === 409) return 'conflict'
    if (error.status === 415 || error.status === 413) return 'invalidPdf'
    if (error.status === 422) return 'invalid'
  }
  return 'unavailable'
}

export default function AdminPage({ user, session, language }: Props) {
  const t = adminText[language]
  const allowed =
    user.roles.includes('uploader') &&
    !user.roles.some((role) => role === 'admin' || role === 'reviewer')
  const [forbidden, setForbidden] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState<AdminDocument>()
  const [failure, setFailure] = useState<Message>()
  const controller = useRef<AbortController>(null)

  useEffect(() => () => controller.current?.abort(), [])
  useEffect(() => {
    if (!allowed) controller.current?.abort()
  }, [allowed])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (controller.current || forbidden || !allowed) return
    const form = event.currentTarget
    setFailure(undefined)
    setSaved(undefined)
    const ac = new AbortController()
    controller.current = ac
    try {
      const data = buildUpload(new FormData(form))
      setSaving(true)
      const draft = await uploadDocument(session, data, ac.signal)
      if (ac.signal.aborted) return
      form.reset()
      setSaved(draft)
    } catch (error) {
      if (ac.signal.aborted) return
      if (error instanceof ApiError && error.status === 403) setForbidden(true)
      else setFailure(message(error))
    } finally {
      if (controller.current === ac) controller.current = null
      if (!ac.signal.aborted) setSaving(false)
    }
  }

  return (
    <main id="main" className="admin-page">
      <div className="wrap">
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
        {!allowed || forbidden ? (
          <p className="admin-notice error" role="alert">
            {t.denied}
          </p>
        ) : (
          <section className="admin-card" aria-labelledby="intake-heading">
            <h2 id="intake-heading">
              <FileUp size={21} aria-hidden="true" />
              {t.form}
            </h2>
            <p className="mt-2">{t.uploadOnly}</p>
            {saved && (
              <div className="admin-notice success" role="status">
                <strong>{saved.title}</strong>
                <p>{t.success}</p>
              </div>
            )}
            {failure && (
              <p className="admin-notice error" role="alert">
                {t[failure]}
              </p>
            )}
            <form onSubmit={submit}>
              <fieldset disabled={saving} className="admin-fields">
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
        )}
      </div>
    </main>
  )
}
