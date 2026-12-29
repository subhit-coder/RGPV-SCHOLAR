import { Camera, CheckCircle2, Clock3, ImageUp, ScanText, ShieldCheck, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { ApiError, type Session } from '../auth/session'
import type { Outline } from '../catalog/api'
import { Evidence, type Reference, SourceDetails, Steps } from '../chat/Replies'
import { chatText } from '../chat/strings'
import type { Language } from '../content'
import { Button, Modal } from '../ui'
import { type Preview, preview, solution, solveBody, validateImage, validQuestion } from './api'
import { type Labels, studyText } from './strings'
import '../chat/chat.css'

type Props = { session: Session; outline: Outline; language: Language }
type Result = ReturnType<typeof solution>
function issue(cause: unknown, solving = false): keyof Labels {
  if (cause instanceof ApiError) {
    switch (cause.status) {
      case 413:
        return 'tooBig'
      case 415:
        return 'invalidFile'
      case 422:
        return solving ? 'invalidQuestion' : 'invalidFile'
      case 404:
        return solving ? 'expired' : 'denied'
      case 403:
        return 'denied'
      case 429:
        return 'wait'
    }
  }
  return 'failed'
}

function Answer({ value, language }: { value: Result; language: Language }) {
  const t = studyText[language]
  const labels = chatText[language]
  const [reference, setReference] = useState<Reference>()
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    heading.current?.focus()
  }, [])
  return (
    <section className="study-box photo-answer">
      <h2 ref={heading} tabIndex={-1}>
        <CheckCircle2 size={20} />
        {t[value.method]}
      </h2>
      {value.reply ? (
        <Evidence reply={value.reply} t={labels} steps={value.steps} open={setReference} />
      ) : (
        <>
          {!!value.steps.length && <Steps steps={value.steps} />}
          <p className="solve-result">{value.conclusion}</p>
        </>
      )}
      {reference && (
        <Modal
          title={labels.source}
          closeLabel={labels.close}
          onDismiss={() => setReference(undefined)}
        >
          <SourceDetails t={labels} reference={reference} />
        </Modal>
      )}
    </section>
  )
}

function Review({
  session,
  outline,
  language,
  receipt,
  again,
}: Props & { receipt: Extract<Preview, { token: string }>; again: () => void }) {
  const t = studyText[language]
  const [index, setIndex] = useState(receipt.candidates.length === 1 ? 0 : -1)
  const [question, setQuestion] = useState(receipt.candidates[index] ?? '')
  const [unit, setUnit] = useState('')
  const [topic, setTopic] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<keyof Labels>()
  const [answer, setAnswer] = useState<Result>()
  const [now, setNow] = useState(Date.now)
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    heading.current?.focus()
  }, [])
  const operation = useRef<AbortController | null>(null)
  const selected = outline.units.find((u) => u.id === unit)
  const remaining = Math.max(0, Math.ceil((receipt.expires - now) / 1000))
  const expired = !remaining || error === 'expired'
  const valid = index >= 0 && validQuestion(question)
  useEffect(() => {
    if (expired) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [expired])
  useEffect(() => () => operation.current?.abort(), [])
  function changed() {
    setConfirmed(false)
    setError(undefined)
    setAnswer(undefined)
  }
  async function solve() {
    if (!valid || !confirmed || operation.current || expired) return
    const controller = new AbortController()
    operation.current = controller
    setBusy(true)
    setError(undefined)
    try {
      const body = solveBody(outline, receipt, index, question, unit, topic, confirmed)
      const raw = await session.solveImage(
        body,
        AbortSignal.any([controller.signal, AbortSignal.timeout(120000)]),
      )
      if (!controller.signal.aborted) setAnswer(solution(raw, outline.id))
    } catch (cause) {
      if (!controller.signal.aborted) setError(issue(cause, true))
    } finally {
      if (!controller.signal.aborted) {
        setBusy(false)
        operation.current = null
      }
    }
  }
  return (
    <div className="photo-review">
      <form
        className="study-box"
        onSubmit={(e) => {
          e.preventDefault()
          void solve()
        }}
      >
        <h2 ref={heading} tabIndex={-1}>
          <ScanText size={20} />
          {t.check}
        </h2>
        <p>{t.edit}</p>
        <fieldset disabled={busy || expired}>
          {receipt.candidates.length > 1 && (
            <label>
              {t.chooseOne}
              <select
                value={index}
                onChange={(event) => {
                  const n = Number(event.target.value)
                  setIndex(n)
                  setQuestion(receipt.candidates[n] ?? '')
                  changed()
                }}
              >
                <option value={-1} disabled>
                  {t.chooseOne}
                </option>
                {Array.from(receipt.candidates.entries()).map(([n, candidate]) => (
                  <option key={n} value={n}>
                    {n + 1}. {candidate.slice(0, 80)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {index >= 0 && (
            <>
              <label>
                {t.text}
                <textarea
                  dir="auto"
                  rows={4}
                  value={question}
                  required
                  maxLength={3000}
                  onChange={(e) => {
                    setQuestion(e.target.value)
                    changed()
                  }}
                />
              </label>
              {!valid && (
                <p className="study-error" role="alert">
                  {t.invalidQuestion}
                </p>
              )}
              <div className="study-pair">
                <label>
                  {t.unit}
                  <select
                    value={unit}
                    onChange={(e) => {
                      setUnit(e.target.value)
                      setTopic('')
                      changed()
                    }}
                  >
                    <option value="">{t.all}</option>
                    {outline.units.map((u) => (
                      <option key={u.id} value={u.id}>
                        {t.unit} {u.number} · {u.title}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  {t.topic}
                  <select
                    disabled={!selected?.topics.length}
                    value={topic}
                    onChange={(e) => {
                      setTopic(e.target.value)
                      changed()
                    }}
                  >
                    <option value="">{t.topics}</option>
                    {selected?.topics.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.title}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <label className="study-confirm">
                <input
                  type="checkbox"
                  checked={confirmed}
                  disabled={!valid}
                  onChange={(e) => {
                    setConfirmed(e.target.checked)
                    setAnswer(undefined)
                  }}
                />
                {t.confirm}
              </label>
            </>
          )}
        </fieldset>
        {expired ? (
          <div className="study-row">
            <p role="status">{t.expired}</p>
            <Button disabled={busy} onClick={again}>
              {t.again}
            </Button>
          </div>
        ) : (
          <div className="study-row">
            <small>
              <Clock3 size={15} />
              {t.expiry} {Math.floor(remaining / 60)}:{String(remaining % 60).padStart(2, '0')}
            </small>
            <Button type="submit" disabled={!valid || !confirmed || busy || !!answer}>
              {busy ? t.solving : t.solve}
            </Button>
          </div>
        )}
        {error && !expired && (
          <p role="alert" className="study-error">
            {t[error]}
          </p>
        )}
      </form>
      {answer && <Answer value={answer} language={language} />}
    </div>
  )
}

export function Photo(props: Props) {
  const t = studyText[props.language]
  const picker = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File>()
  const [url, setUrl] = useState('')
  const [ready, setReady] = useState(false)
  const [reading, setReading] = useState(false)
  const [result, setResult] = useState<Preview>()
  const [error, setError] = useState<keyof Labels>()
  const operation = useRef<AbortController | null>(null)
  useEffect(() => () => operation.current?.abort(), [])
  useEffect(() => {
    if (!file) return
    const local = URL.createObjectURL(file)
    setUrl(local)
    return () => URL.revokeObjectURL(local)
  }, [file])
  function clear(reason?: keyof Labels) {
    operation.current?.abort()
    operation.current = null
    setFile(undefined)
    setReady(false)
    setUrl('')
    setReading(false)
    setResult(undefined)
    setError(reason)
  }
  async function choose(files: File[]) {
    if (!files.length) return
    clear()
    const image = files[0]
    if (!image || files.length !== 1) {
      setError('oneFile')
      return
    }
    const controller = new AbortController()
    operation.current = controller
    try {
      await validateImage(image)
      if (!controller.signal.aborted) setFile(image)
    } catch (cause) {
      if (!controller.signal.aborted) setError(issue(cause))
    } finally {
      if (!controller.signal.aborted) operation.current = null
    }
  }
  async function read() {
    if (!file || !ready || operation.current) return
    const controller = new AbortController()
    operation.current = controller
    setError(undefined)
    setResult(undefined)
    setReading(true)
    try {
      const raw = await props.session.recognize(
        file,
        AbortSignal.any([controller.signal, AbortSignal.timeout(65000)]),
      )
      if (!controller.signal.aborted) setResult(preview(raw))
    } catch (cause) {
      if (!controller.signal.aborted) setError(issue(cause))
    } finally {
      if (!controller.signal.aborted) {
        setReading(false)
        operation.current = null
      }
    }
  }
  const receipt = result && 'token' in result ? result : undefined
  return (
    <div className="photo-grid">
      <section className="study-box photo-pick">
        <h2>
          <Camera size={20} />
          {t.pick}
        </h2>
        <p>{t.guide}</p>
        <input
          type="file"
          hidden
          ref={picker}
          accept="image/png,image/jpeg,image/webp"
          aria-label={t.pick}
          onChange={(e) => {
            void choose(Array.from(e.target.files ?? []))
            e.target.value = ''
          }}
        />
        <button
          type="button"
          className="photo-drop"
          onClick={() => picker.current?.click()}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault()
            void choose(Array.from(e.dataTransfer.files))
          }}
        >
          {url ? (
            <img
              key={url}
              src={url}
              alt={t.preview}
              onError={() => clear('invalidFile')}
              onLoad={(e) => {
                const { naturalWidth: w, naturalHeight: h } = e.currentTarget
                if (Math.min(w, h) < 32 || Math.max(w, h) > 8192 || w * h > 16000000)
                  clear('invalidFile')
                else setReady(true)
              }}
            />
          ) : (
            <>
              <span>
                <ImageUp size={31} />
              </span>
              <strong>{t.drop}</strong>
            </>
          )}
          <span className="button secondary">{file ? t.replace : t.pick}</span>
          <small>{t.formats}</small>
        </button>
        {error && (
          <p className="study-error" role="alert">
            {t[error]}
          </p>
        )}
        {file && (
          <div className="study-row">
            <Button tone="secondary" onClick={() => clear()}>
              <Trash2 size={16} />
              {reading ? t.cancel : t.remove}
            </Button>
            {!receipt && (
              <Button disabled={!ready || reading} onClick={() => void read()}>
                {reading ? t.reading : t.upload}
              </Button>
            )}
          </div>
        )}
        <p className="photo-privacy">
          <ShieldCheck size={18} />
          {t.privacy}
        </p>
      </section>
      {receipt ? (
        <Review {...props} receipt={receipt} again={() => void read()} />
      ) : (
        <div className="study-box study-state">
          <ScanText size={38} />
          <h2>{t.check}</h2>
          <p role="status">
            {reading ? t.reading : result && !('token' in result) ? t[result.status] : t.edit}
          </p>
        </div>
      )}
    </div>
  )
}
