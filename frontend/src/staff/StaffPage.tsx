import { useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import type { Account } from '../auth/api'
import { ApiError, type Session } from '../auth/session'
import { readOutline } from '../catalog/api'
import { isId } from '../chat/api'
import type { Language } from '../content'
import { Button } from '../ui'
import {
  decide,
  documents,
  key,
  limit,
  page,
  preview,
  type ReviewDocument,
  saveSource,
  versionRecord,
} from './api'
import './staff.css'

type Props = { user: Account; session: Session; language: Language }
type Text = (typeof strings)[Language]
type FormDataHandler = (data: FormData, signal: AbortSignal) => Promise<void>
const options = { gcTime: 0, retry: false, networkMode: 'always' } as const

const strings = {
  en: {
    title: 'Academic review',
    back: 'Back to account',
    denied: 'Reviewer or release administrator access required.',
    intro:
      'Compare PDFs with extracted text, verify permissions, and prepare the exact course version before release.',
    queue: 'Private document queue',
    all: 'All review states',
    draft: 'Draft',
    approved: 'Approved',
    rejected: 'Rejected',
    loading: 'Loading…',
    empty: 'No documents match this filter.',
    refresh: 'Refresh',
    previous: 'Previous',
    next: 'Next',
    source: 'Download private PDF',
    rights: 'Reuse rights reference',
    close: 'Close document',
    page: 'Page',
    raw: 'Original extraction',
    effective: 'Effective text',
    pending: 'This page is not ready. Refresh after extraction finishes.',
    checked: 'Page checked',
    unchecked: 'Page not checked',
    compare: 'I compared this page with the original PDF.',
    correct: 'Full corrected page (optional)',
    confirmText:
      'Leave blank only to confirm the original extraction. An existing correction is not removed by accident.',
    savePage: 'Record page decision',
    approve: 'Approve reviewed source',
    reject: 'Reject source',
    reopen: 'Reopen source',
    publication: 'Release controls',
    scope: 'Syllabus version ID',
    scopeHint:
      'Use the exact version ID. Published version IDs are also available in the dashboard URL.',
    content: 'I verified the text and scope.',
    permission: 'I verified permission to use this material.',
    evidence: 'Permission evidence ID',
    reason: 'Reason',
    examType: 'Exam type',
    session: 'Exam session',
    year: 'Verified exam year (optional)',
    code: 'Printed paper code (optional)',
    date: 'Verified exam date (optional)',
    marks: 'Verified marks (optional)',
    addUnit: 'Add syllabus unit',
    addTopic: 'Add unit topic',
    ordinal: 'Number / position',
    unit: 'Unit',
    unitTitle: 'Unit or topic title',
    question: 'Question',
    questionNumber: 'Question number',
    questionPage: 'Source page',
    questionText: 'Verified wording exactly as on the effective page',
    units: 'Matching syllabus units',
    addQuestion: 'Add question',
    remove: 'Remove',
    loadedScope: 'Published syllabus loaded',
    scopeError: 'No visible published syllabus matches that ID.',
    preview: 'Load current release preview',
    complete: 'Outline structurally complete',
    incomplete: 'Outline is not complete.',
    verify:
      'I checked this preview against the approved source and intend to publish this version.',
    publish: 'Publish verified version',
    withdraw: 'Withdraw published source',
    withdrawConfirm: 'I understand that withdrawal may hide linked material.',
    linkSource: 'Attach approved source to this draft syllabus',
    linkHint: 'Attaching does not publish or replace an existing link.',
    save: 'Saved. Nothing is visible to students unless explicitly published.',
    published: 'Published this verified version.',
    removed: 'Withdrawn. Review records remain private.',
    failed: 'Could not complete the action. Check the fields and try again.',
    conflict:
      'This record changed or is not ready. Refresh and review the latest state before trying again.',
    unavailable: 'The review service is unavailable. Try again once it is ready.',
  },
  hi: {
    title: 'शैक्षणिक समीक्षा',
    back: 'खाते पर वापस जाएँ',
    denied: 'समीक्षक या प्रकाशन एडमिन की अनुमति ज़रूरी है।',
    intro: 'PDF और निकाले गए टेक्स्ट की तुलना करें। प्रकाशन से पहले अनुमति और सिलेबस का सही संस्करण जाँचें।',
    queue: 'निजी दस्तावेज़ सूची',
    all: 'सभी समीक्षा स्थितियाँ',
    draft: 'ड्राफ़्ट',
    approved: 'स्वीकृत',
    rejected: 'अस्वीकृत',
    loading: 'लोड हो रहा है…',
    empty: 'इस फ़िल्टर में कोई दस्तावेज़ नहीं है।',
    refresh: 'रीफ़्रेश',
    previous: 'पिछला',
    next: 'अगला',
    source: 'निजी PDF डाउनलोड करें',
    rights: 'इस्तेमाल की अनुमति का संदर्भ',
    close: 'दस्तावेज़ बंद करें',
    page: 'पेज',
    raw: 'मूल निकाला गया टेक्स्ट',
    effective: 'अभी लागू टेक्स्ट',
    pending: 'यह पेज तैयार नहीं है। प्रोसेसिंग के बाद रीफ़्रेश करें।',
    checked: 'पेज जाँचा गया',
    unchecked: 'पेज अभी नहीं जाँचा गया',
    compare: 'मैंने इस पेज को मूल PDF से मिलाया है।',
    correct: 'पूरा संशोधित पेज (वैकल्पिक)',
    confirmText: 'केवल मूल टेक्स्ट की पुष्टि के लिए खाली छोड़ें। मौजूदा सुधार गलती से नहीं हटाया जाएगा।',
    savePage: 'पेज की समीक्षा सेव करें',
    approve: 'समीक्षित स्रोत स्वीकार करें',
    reject: 'स्रोत अस्वीकार करें',
    reopen: 'स्रोत फिर खोलें',
    publication: 'प्रकाशन नियंत्रण',
    scope: 'सिलेबस संस्करण ID',
    scopeHint: 'सही संस्करण ID इस्तेमाल करें। प्रकाशित संस्करण की ID डैशबोर्ड के URL में भी होती है।',
    content: 'मैंने टेक्स्ट और सही सिलेबस की पुष्टि की है।',
    permission: 'मैंने सामग्री इस्तेमाल करने की अनुमति की पुष्टि की है।',
    evidence: 'अनुमति प्रमाण ID',
    reason: 'कारण',
    examType: 'परीक्षा का प्रकार',
    session: 'परीक्षा सत्र',
    year: 'सत्यापित परीक्षा वर्ष (वैकल्पिक)',
    code: 'प्रश्नपत्र पर छपा कोड (वैकल्पिक)',
    date: 'सत्यापित परीक्षा तारीख (वैकल्पिक)',
    marks: 'सत्यापित अंक (वैकल्पिक)',
    addUnit: 'सिलेबस की इकाई जोड़ें',
    addTopic: 'इकाई का विषय जोड़ें',
    ordinal: 'संख्या / क्रम',
    unit: 'इकाई',
    unitTitle: 'इकाई या विषय का नाम',
    question: 'प्रश्न',
    questionNumber: 'प्रश्न संख्या',
    questionPage: 'स्रोत पेज',
    questionText: 'स्रोत पेज पर मौजूद सत्यापित शब्द',
    units: 'सिलेबस की संबंधित इकाइयाँ',
    addQuestion: 'प्रश्न जोड़ें',
    remove: 'हटाएँ',
    loadedScope: 'प्रकाशित सिलेबस मिल गया',
    scopeError: 'इस ID से कोई प्रकाशित सिलेबस नहीं मिला।',
    preview: 'वर्तमान प्रकाशन पूर्वावलोकन देखें',
    complete: 'आउटलाइन का ढाँचा पूरा है',
    incomplete: 'आउटलाइन पूरी नहीं है।',
    verify: 'मैंने पूर्वावलोकन को स्वीकृत स्रोत से मिलाया है और इस संस्करण को प्रकाशित करना चाहता हूँ।',
    publish: 'सत्यापित संस्करण प्रकाशित करें',
    withdraw: 'प्रकाशित स्रोत वापस लें',
    withdrawConfirm: 'मैं समझता हूँ कि इससे जुड़ी सामग्री छिप सकती है।',
    linkSource: 'इस ड्राफ़्ट सिलेबस से स्वीकृत स्रोत जोड़ें',
    linkHint: 'इससे न प्रकाशन होगा, न पहले से जुड़ा स्रोत बदलेगा।',
    save: 'सेव हो गया। स्पष्ट रूप से प्रकाशित किए बिना छात्र इसे नहीं देख सकते।',
    published: 'सत्यापित संस्करण प्रकाशित हो गया।',
    removed: 'स्रोत वापस लिया गया। समीक्षा रिकॉर्ड निजी हैं।',
    failed: 'कार्रवाई पूरी नहीं हुई। फ़ील्ड जाँचें और फिर कोशिश करें।',
    conflict: 'रिकॉर्ड बदल गया है या अभी तैयार नहीं है। रीफ़्रेश करके नई स्थिति जाँचें।',
    unavailable: 'समीक्षा सेवा उपलब्ध नहीं है। सेवा तैयार होने पर दोबारा प्रयास करें।',
  },
} as const

const string = (data: FormData, key: string) => String(data.get(key) ?? '').trim()
const confirmed = (data: FormData, key: string) => {
  if (data.get(key) !== 'on') throw new Error('Confirmation missing')
  return true
}
const labelOf = (value: unknown) =>
  value instanceof ApiError
    ? value.status === 403
      ? 'denied'
      : value.status === 409
        ? 'conflict'
        : value.status === 503
          ? 'unavailable'
          : 'failed'
    : 'failed'

export default function StaffPage({ user, session, language }: Props) {
  const t = strings[language]
  const admin = user.roles.includes('admin')
  const allowed = admin || user.roles.includes('reviewer')
  const [filter, setFilter] = useState('')
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState<string>()
  const q = useQuery({
    ...options,
    queryKey: ['staff-queue', user.id, filter, offset],
    enabled: allowed,
    queryFn: ({ signal }) => documents(session, filter, offset, signal),
  })
  const active = q.isSuccess ? q.data.items.find((item) => item.id === selected) : undefined
  return (
    <main id="main" className="staff-page">
      <div className="wrap">
        <header className="staff-header">
          <Link to="/account">{t.back}</Link>
          <h1>{t.title}</h1>
          <p>{t.intro}</p>
        </header>
        {!allowed ? (
          <p role="alert">{t.denied}</p>
        ) : (
          <div className="staff-grid">
            <section className="staff-card" aria-labelledby="staff-queue-heading">
              <h2 id="staff-queue-heading">{t.queue}</h2>
              <div className="staff-row">
                <select
                  aria-label={t.queue}
                  value={filter}
                  onChange={(e) => {
                    setFilter(e.target.value)
                    setSelected(undefined)
                    setOffset(0)
                  }}
                >
                  <option value="">{t.all}</option>
                  <option value="draft">{t.draft}</option>
                  <option value="approved">{t.approved}</option>
                  <option value="rejected">{t.rejected}</option>
                </select>
                <Button tone="secondary" onClick={() => void q.refetch()}>
                  {t.refresh}
                </Button>
              </div>
              {q.isPending && <p role="status">{t.loading}</p>}
              {q.isError && <p role="alert">{t[labelOf(q.error)]}</p>}
              {q.isSuccess &&
                (q.data.items.length ? (
                  <ul className="staff-queue">
                    {q.data.items.map((item) => (
                      <li key={item.id}>
                        <Button
                          tone="secondary"
                          aria-pressed={item.id === selected}
                          onClick={() => setSelected(item.id)}
                        >
                          <span>{item.title}</span>
                          <small>
                            {t[item.state]} · {item.checked}/{item.total}
                          </small>
                        </Button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p>{t.empty}</p>
                ))}
              <div className="staff-row">
                <Button
                  tone="secondary"
                  disabled={!offset || q.isFetching}
                  onClick={() => {
                    setOffset((v) => v - limit)
                    setSelected(undefined)
                  }}
                >
                  {t.previous}
                </Button>
                <Button
                  tone="secondary"
                  disabled={!q.data?.more || q.isFetching || offset + limit > 100000}
                  onClick={() => {
                    setOffset((v) => v + limit)
                    setSelected(undefined)
                  }}
                >
                  {t.next}
                </Button>
              </div>
            </section>
            {active && (
              <DocumentPanel
                key={active.id}
                initial={active}
                user={user}
                session={session}
                language={language}
                close={() => setSelected(undefined)}
              />
            )}
          </div>
        )}
      </div>
    </main>
  )
}

function DocumentPanel({
  initial,
  user,
  session,
  language,
  close,
}: Props & { initial: ReviewDocument; close: () => void }) {
  const t = strings[language]
  const [number, setNumber] = useState(1)
  const [receipt, setReceipt] = useState<ReviewDocument>()
  const doc = receipt && receipt.review > initial.review ? receipt : initial
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<keyof Text>()
  const request = useRef<AbortController>(null)
  const cache = useQueryClient()
  const admin = user.roles.includes('admin')
  const finalState = doc.visibility === 'withdrawn' || doc.visibility === 'superseded'
  const p = useQuery({
    ...options,
    queryKey: ['staff-page', user.id, doc.id, number, doc.review],
    queryFn: ({ signal }) => page(session, doc.id, number, signal),
  })
  useEffect(() => () => request.current?.abort(), [])
  const data = p.isSuccess ? p.data : null
  const pageCurrent = data !== null && data.review === doc.review
  const refresh = () => void cache.invalidateQueries({ queryKey: ['staff-queue', user.id] })

  function run(work: (signal: AbortSignal) => Promise<void>, ok?: keyof Text) {
    if (request.current) return
    const ac = new AbortController()
    request.current = ac
    setBusy(true)
    setNotice(undefined)
    void work(ac.signal)
      .then(() => {
        if (!ac.signal.aborted && ok) setNotice(ok)
      })
      .catch((err: unknown) => {
        if (!ac.signal.aborted) setNotice(labelOf(err))
      })
      .finally(() => {
        if (request.current === ac) request.current = null
        if (!ac.signal.aborted) setBusy(false)
      })
  }
  function form(handler: FormDataHandler, ok: keyof Text = 'save') {
    return (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault()
      const fields = new FormData(event.currentTarget)
      run((signal) => handler(fields, signal), ok)
    }
  }
  async function change(
    action: Parameters<typeof decide>[2],
    payload: object,
    signal: AbortSignal,
  ) {
    const next = await decide(session, doc, action, payload, signal)
    if (!signal.aborted) {
      setReceipt(next)
      refresh()
    }
  }

  return (
    <article className="staff-card staff-detail" aria-labelledby="staff-document-heading">
      <div className="staff-row staff-spread">
        <h2 id="staff-document-heading">{doc.title}</h2>
        <Button tone="secondary" onClick={close}>
          {t.close}
        </Button>
      </div>
      <p>
        {t[doc.state]} · {doc.checked}/{doc.total}
      </p>
      <p>
        <strong>{t.rights}:</strong> {doc.rights}
      </p>
      {doc.source && <p className="staff-source">{doc.source}</p>}
      <div className="staff-row">
        <Button
          tone="secondary"
          disabled={busy}
          onClick={() => run((signal) => saveSource(session, doc.id, signal))}
        >
          {t.source}
        </Button>
        <Button
          tone="secondary"
          disabled={busy}
          onClick={() => {
            refresh()
            void p.refetch()
          }}
        >
          {t.refresh}
        </Button>
      </div>
      {notice && (
        <p
          className="staff-notice"
          role={['save', 'published', 'removed'].includes(notice) ? 'status' : 'alert'}
        >
          {t[notice]}
        </p>
      )}
      <section className="staff-section">
        <h3>
          {t.page} {number} / {doc.total}
        </h3>
        <div className="staff-row">
          <Button
            tone="secondary"
            disabled={busy || number === 1}
            onClick={() => setNumber(number - 1)}
          >
            {t.previous}
          </Button>
          <Button
            tone="secondary"
            disabled={busy || number === doc.total}
            onClick={() => setNumber(number + 1)}
          >
            {t.next}
          </Button>
        </div>
        {p.isPending ? (
          <p>{t.loading}</p>
        ) : p.isError ? (
          <p role="alert">{t[labelOf(p.error)]}</p>
        ) : data ? (
          <>
            <p>{data.checked ? t.checked : t.unchecked}</p>
            <details>
              <summary>{t.raw}</summary>
              <pre>{data.raw}</pre>
            </details>
            <details open>
              <summary>{t.effective}</summary>
              <pre>{data.effective}</pre>
            </details>
            {doc.state === 'draft' && !finalState && (
              <form
                key={`${number}-${doc.review}`}
                className="staff-form"
                onSubmit={form(async (f, signal) => {
                  const correction = String(f.get('correction') ?? '')
                  await change(
                    `pages/${number}`,
                    {
                      checked: confirmed(f, 'compare'),
                      ...(correction || data.correction !== null
                        ? { corrected_text: correction || data.correction }
                        : {}),
                    },
                    signal,
                  )
                })}
              >
                <label>
                  {t.correct}
                  <textarea name="correction" maxLength={200000} rows={4} />
                </label>
                <small>{t.confirmText}</small>
                <label className="staff-check">
                  <input name="compare" type="checkbox" required />
                  {t.compare}
                </label>
                <Button type="submit" disabled={busy || !pageCurrent}>
                  {t.savePage}
                </Button>
              </form>
            )}
          </>
        ) : (
          <p>{t.pending}</p>
        )}
      </section>
      {!finalState && doc.state === 'draft' && doc.visibility === 'unpublished' && (
        <ApprovalForm key={doc.review} {...{ doc, session, user, t, busy, form, change }} />
      )}
      {!finalState && doc.visibility === 'unpublished' && doc.state !== 'approved' && (
        <form
          key={`reason-${doc.review}`}
          className="staff-form staff-section"
          onSubmit={form(async (f, signal) => {
            await change(
              doc.state === 'rejected' ? 'reopen' : 'reject',
              { note: string(f, 'note') },
              signal,
            )
          })}
        >
          <label>
            {t.reason}
            <input name="note" minLength={8} maxLength={1000} required />
          </label>
          <Button type="submit" tone="secondary" disabled={busy}>
            {doc.state === 'rejected' ? t.reopen : t.reject}
          </Button>
        </form>
      )}
      {admin && doc.state === 'approved' && !finalState && (
        <Release key={doc.review} {...{ doc, session, t, busy, form, change, run }} />
      )}
    </article>
  )
}

type Tools = {
  doc: ReviewDocument
  session: Session
  t: Text
  busy: boolean
  form: (work: FormDataHandler, ok?: keyof Text) => (event: FormEvent<HTMLFormElement>) => void
  change: (
    action: Parameters<typeof decide>[2],
    payload: object,
    signal: AbortSignal,
  ) => Promise<void>
}
function ApprovalForm({ doc, session, user, t, busy, form, change }: Tools & { user: Account }) {
  const [scope, setScope] = useState('')
  const [questions, setQuestions] = useState([0])
  const next = useRef(1)
  const outline = useQuery({
    ...options,
    queryKey: ['staff-published-syllabus', user.id, scope],
    enabled: doc.kind !== 'syllabus' && isId(scope),
    queryFn: ({ signal }) => readOutline(session, null, key(scope), signal),
  })
  const selected = outline.isSuccess ? outline.data : undefined
  return (
    <form
      className="staff-form staff-section"
      onSubmit={form(async (f, signal) => {
        const evidence_reference = string(f, 'evidence')
        if (!/^[A-Za-z0-9][A-Za-z0-9._/-]{5,159}$/.test(evidence_reference))
          throw new Error('Invalid reference')
        const body = {
          content_verified: confirmed(f, 'content'),
          rights_verified: confirmed(f, 'rights'),
          evidence_reference,
        }
        if (doc.kind === 'syllabus') {
          await change('approve', body, signal)
          return
        }
        if (!selected) throw new Error('Missing published syllabus')
        if (doc.kind === 'notes') {
          await change('approve', { ...body, syllabus_version_id: selected.id }, signal)
          return
        }
        const reviewedQuestions = questions.map((id) => {
          const page_number = Number(string(f, `page-${id}`))
          const unit_ids = f.getAll(`units-${id}`).map(key)
          if (
            !Number.isInteger(page_number) ||
            page_number < 1 ||
            page_number > doc.total ||
            !unit_ids.length ||
            unit_ids.some((u) => !selected.units.some((v) => u === v.id))
          )
            throw new Error('Invalid question scope')
          return {
            number: string(f, `number-${id}`),
            page_number,
            approved_text: string(f, `text-${id}`),
            ...(string(f, `marks-${id}`) ? { marks: string(f, `marks-${id}`) } : {}),
            unit_ids,
          }
        })
        if (new Set(reviewedQuestions.map((q) => q.number)).size !== reviewedQuestions.length)
          throw new Error('Repeated question number')
        const year = string(f, 'year')
        await change(
          'approve',
          {
            ...body,
            syllabus_version_id: selected.id,
            exam: {
              subject_id: selected.subjectId,
              exam_type: string(f, 'exam-type'),
              session_label: string(f, 'session'),
              ...(year ? { exam_year: Number(year) } : {}),
              ...(string(f, 'date') ? { session_date: string(f, 'date') } : {}),
              ...(string(f, 'code') ? { paper_code: string(f, 'code') } : {}),
              questions: reviewedQuestions,
            },
          },
          signal,
        )
      })}
    >
      <h3>{t.approve}</h3>
      {doc.kind !== 'syllabus' && (
        <>
          <label>
            {t.scope}
            <input value={scope} onChange={(e) => setScope(e.target.value.trim())} required />
          </label>
          <small>{t.scopeHint}</small>
          {outline.isError && <p role="alert">{t.scopeError}</p>}
          {selected && (
            <p>
              {t.loadedScope}: {selected.code} · {selected.subject} · {selected.scheme}
            </p>
          )}
        </>
      )}
      {doc.kind === 'exam' && selected && (
        <>
          <label>
            {t.examType}
            <input name="exam-type" required maxLength={160} />
          </label>
          <label>
            {t.session}
            <input name="session" required maxLength={160} />
          </label>
          <label>
            {t.year}
            <input name="year" type="number" min={1000} max={9999} />
          </label>
          <label>
            {t.code}
            <input name="code" maxLength={160} />
          </label>
          <label>
            {t.date}
            <input name="date" type="date" />
          </label>
          {questions.map((id, index) => (
            <fieldset className="staff-question" key={id}>
              <legend>
                {t.question} {index + 1}
              </legend>
              <label>
                {t.questionNumber}
                <input name={`number-${id}`} required maxLength={160} />
              </label>
              <label>
                {t.questionPage}
                <input name={`page-${id}`} required type="number" min={1} max={doc.total} />
              </label>
              <label>
                {t.questionText}
                <textarea name={`text-${id}`} required maxLength={10000} rows={3} />
              </label>
              <label>
                {t.marks}
                <input name={`marks-${id}`} type="number" min={0} max={9999.99} step="0.01" />
              </label>
              <fieldset>
                <legend>{t.units}</legend>
                {selected.units.map((u) => (
                  <label className="staff-check" key={u.id}>
                    <input type="checkbox" name={`units-${id}`} value={u.id} />
                    {u.number}. {u.title}
                  </label>
                ))}
              </fieldset>
              <Button
                tone="secondary"
                disabled={questions.length === 1 || busy}
                onClick={() => setQuestions((rows) => rows.filter((row) => row !== id))}
              >
                {t.remove}
              </Button>
            </fieldset>
          ))}
          <Button
            tone="secondary"
            disabled={questions.length >= 200 || busy}
            onClick={() => {
              const id = next.current++
              setQuestions((items) => [...items, id])
            }}
          >
            {t.addQuestion}
          </Button>
        </>
      )}
      <label>
        {t.evidence}
        <input name="evidence" required minLength={6} maxLength={160} />
      </label>
      <label className="staff-check">
        <input name="content" type="checkbox" required />
        {t.content}
      </label>
      <label className="staff-check">
        <input name="rights" type="checkbox" required />
        {t.permission}
      </label>
      <Button
        type="submit"
        disabled={busy || doc.checked !== doc.total || (doc.kind !== 'syllabus' && !selected)}
      >
        {t.approve}
      </Button>
    </form>
  )
}

function Release({
  doc,
  session,
  t,
  busy,
  form,
  change,
  run,
}: Tools & {
  run: (work: (signal: AbortSignal) => Promise<void>, ok?: keyof Text) => void
}) {
  const [scope, setScope] = useState('')
  const [target, setTarget] = useState<Awaited<ReturnType<typeof preview>>>()
  const [linkable, setLinkable] = useState(false)
  return (
    <section className="staff-section">
      <h3>{t.publication}</h3>
      <div className="staff-form">
        <label>
          {t.scope}
          <input
            value={scope}
            disabled={busy}
            onChange={(e) => {
              setScope(e.target.value.trim())
              setTarget(undefined)
              setLinkable(false)
            }}
          />
        </label>
        <Button
          tone="secondary"
          disabled={busy || !isId(scope)}
          onClick={() =>
            run(async (signal) => {
              const result = await preview(session, scope, signal)
              if (!signal.aborted) {
                setLinkable(doc.kind === 'syllabus' && result.source === null)
                setTarget(result)
              }
            })
          }
        >
          {t.preview}
        </Button>
        {target && (
          <>
            <p>
              {target.branch} · {target.semester} · {target.subjectCode} {target.subject} ·{' '}
              {target.scheme} · {target.effective ?? '—'}
            </p>
            <p>{target.complete ? t.complete : t.incomplete}</p>
            <ol className="staff-outline">
              {target.outline.map((unit) => (
                <li key={unit.id}>
                  <strong>
                    {unit.number}. {unit.title}
                  </strong>
                  <ol>
                    {unit.topics.map((topic) => (
                      <li key={topic.id}>
                        {topic.position}. {topic.title}
                      </li>
                    ))}
                  </ol>
                </li>
              ))}
            </ol>
            {doc.kind === 'syllabus' && target.status === 'draft' && target.source === doc.id && (
              <OutlineForms
                key={target.token}
                {...{ session, target, busy, t, form }}
                onChange={setTarget}
              />
            )}

            {linkable && (
              <>
                <p>{t.linkHint}</p>
                <Button
                  tone="secondary"
                  disabled={busy}
                  onClick={() =>
                    run(async (signal) => {
                      const draft = await versionRecord(session, target.id, signal)
                      if (draft.status !== 'draft' || draft.source !== null) throw new ApiError(409)
                      await session.review(
                        `admin/versions/${draft.id}`,
                        'PATCH',
                        signal,
                        undefined,
                        {
                          revision: draft.revision,
                          document_version_id: doc.id,
                        },
                      )
                      if (!signal.aborted) {
                        setTarget(undefined)
                        setLinkable(false)
                      }
                    }, 'save')
                  }
                >
                  {t.linkSource}
                </Button>
              </>
            )}
          </>
        )}
      </div>
      {target?.complete && (doc.kind !== 'syllabus' || target.source === doc.id) && (
        <form
          key={target.token}
          className="staff-form"
          onSubmit={form(async (f, signal) => {
            await change(
              'publish',
              {
                syllabus_version_id: target.id,
                outline_token: target.token,
                scope_verified: confirmed(f, 'verify'),
              },
              signal,
            )
          }, 'published')}
        >
          <label className="staff-check">
            <input name="verify" type="checkbox" required />
            {t.verify}
          </label>
          <Button type="submit" disabled={busy}>
            {t.publish}
          </Button>
        </form>
      )}
      {doc.visibility === 'published' && (
        <form
          className="staff-form staff-section"
          onSubmit={form(async (f, signal) => {
            confirmed(f, 'withdraw')
            await change('withdraw', { note: string(f, 'note') }, signal)
          }, 'removed')}
        >
          <label>
            {t.reason}
            <input name="note" minLength={8} maxLength={1000} required />
          </label>
          <label className="staff-check">
            <input name="withdraw" type="checkbox" required />
            {t.withdrawConfirm}
          </label>
          <Button type="submit" tone="secondary" disabled={busy}>
            {t.withdraw}
          </Button>
        </form>
      )}
    </section>
  )
}

function OutlineForms({
  session,
  target,
  busy,
  t,
  form,
  onChange,
}: {
  session: Session
  target: Awaited<ReturnType<typeof preview>>
  busy: boolean
  t: Text
  form: Tools['form']
  onChange: (value: Awaited<ReturnType<typeof preview>>) => void
}) {
  async function add(kind: 'unit' | 'topic', f: FormData, signal: AbortSignal) {
    const ordinal = Number(string(f, 'number'))
    const title = string(f, 'title')
    if (!Number.isInteger(ordinal) || ordinal < 1 || !title) throw new ApiError(422)
    if (kind === 'unit') {
      await session.review('admin/units', 'POST', signal, undefined, {
        syllabus_version_id: target.id,
        title,
        number: ordinal,
      })
    } else {
      const id = key(f.get('unit'))
      if (!target.outline.some((u) => u.id === id)) throw new ApiError(422)
      await session.review('admin/topics', 'POST', signal, undefined, {
        unit_id: id,
        title,
        position: ordinal,
      })
    }
    const next = await preview(session, target.id, signal)
    if (!signal.aborted) onChange(next)
  }
  return (
    <div className="staff-section">
      <form className="staff-form" onSubmit={form((f, signal) => add('unit', f, signal))}>
        <label>
          {t.ordinal}
          <input name="number" required type="number" min={1} max={32767} />
        </label>
        <label>
          {t.unitTitle}
          <input name="title" required maxLength={300} />
        </label>
        <Button type="submit" tone="secondary" disabled={busy}>
          {t.addUnit}
        </Button>
      </form>
      {!!target.outline.length && (
        <form className="staff-form" onSubmit={form((f, signal) => add('topic', f, signal))}>
          <label>
            {t.unit}
            <select name="unit" required>
              {target.outline.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.number}. {u.title}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t.ordinal}
            <input name="number" required type="number" min={1} max={2147483647} />
          </label>
          <label>
            {t.unitTitle}
            <input name="title" required maxLength={500} />
          </label>
          <Button type="submit" tone="secondary" disabled={busy}>
            {t.addTopic}
          </Button>
        </form>
      )}
    </div>
  )
}
