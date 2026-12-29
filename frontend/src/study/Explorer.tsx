import { useQuery } from '@tanstack/react-query'
import {
  ArrowLeft,
  ArrowRight,
  BookOpenCheck,
  FileSearch,
  Filter,
  Layers,
  Search,
  X,
} from 'lucide-react'
import { useState } from 'react'
import { ApiError, type Session } from '../auth/session'
import type { Outline } from '../catalog/api'
import { Button, Skeleton } from '../ui'
import { blank, limit, modes, type Params, type Question, readPage, validFilters } from './api'
import type { Labels } from './strings'

type Props = { outline: Outline; session: Session; userId: string; t: Labels }
const initial: Params = { mode: 'questions', offset: 0, filters: blank }

function QuestionCard({ q, t, showPaper }: { q: Question; t: Labels; showPaper?: () => void }) {
  return (
    <article className="exam-card">
      <div className="exam-meta">
        <span className="exam-number">
          {t.question} {q.number}
        </span>
        <span>
          {q.exam} · {q.session} · {q.date ?? q.year ?? t.yearUnknown}
        </span>
        <strong>{q.marks === null ? t.marksUnknown : `${q.marks} ${t.marks}`}</strong>
      </div>
      <p dir="auto">{q.source.text}</p>
      <div className="exam-footer">
        <span>
          {t.unit} {q.units.join(', ')}
        </span>
        <span>
          <BookOpenCheck size={15} />
          {q.source.title}
          {q.code && ` · ${q.code}`} · {t.page} {q.source.page} · {t.revision} {q.source.revision}
        </span>
        {showPaper && (
          <button type="button" className="study-link" onClick={showPaper}>
            {t.paper}
          </button>
        )}
      </div>
    </article>
  )
}

export function Explorer({ session, userId, outline, t }: Props) {
  const [params, setParams] = useState(initial)
  const [draft, setDraft] = useState(blank)
  const [invalid, setInvalid] = useState(false)
  const result = useQuery({
    queryKey: ['pyq', userId, outline.id, params],
    gcTime: 0,
    retry: false,
    networkMode: 'always',
    queryFn: ({ signal }) => readPage(session, outline, params, signal),
  })
  const data = result.isSuccess ? result.data : undefined
  const status = result.error instanceof ApiError ? result.error.status : 0
  const mode = params.mode
  const restricted = params.document_version_id || params.family_id
  function apply(next: Params) {
    setDraft(next.filters)
    setParams(next)
    setInvalid(false)
  }
  function field(
    name: 'contains' | 'session' | 'exam_type' | 'year' | 'marks',
    label: string,
    placeholder: string,
  ) {
    return (
      <label>
        {label}
        <input
          value={draft[name]}
          placeholder={placeholder}
          maxLength={name === 'year' ? 4 : name === 'marks' ? 7 : 160}
          inputMode={name === 'year' ? 'numeric' : name === 'marks' ? 'decimal' : 'text'}
          onChange={(e) => {
            setInvalid(false)
            setDraft({ ...draft, [name]: e.target.value })
          }}
        />
      </label>
    )
  }
  const empty = data && !data.groups.length && !data.questions.length
  const pending = Object.keys(blank).some(
    (field) => draft[field as keyof typeof blank] !== params.filters[field as keyof typeof blank],
  )
  return (
    <div className="study-grid">
      <aside className="study-box exam-side" aria-label={t.filter}>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (!validFilters(draft)) {
              setInvalid(true)
              return
            }
            apply({ ...params, offset: 0, filters: draft })
          }}
        >
          <div className="study-row">
            <h2>
              <Filter size={18} />
              {t.filter}
            </h2>
            <button
              type="button"
              className="study-link"
              onClick={() => apply({ ...initial, mode })}
            >
              {t.reset}
            </button>
          </div>
          <label>
            {t.unit}
            <select
              value={draft.unit_id}
              onChange={(e) => setDraft({ ...draft, unit_id: e.target.value })}
            >
              <option value="">{t.all}</option>
              {outline.units.map((unit) => (
                <option key={unit.id} value={unit.id}>
                  {t.unit} {unit.number} · {unit.title}
                </option>
              ))}
            </select>
          </label>
          <div className="study-pair">
            {field('year', t.year, t.any)}
            {field('marks', t.marks, t.any)}
          </div>
          {field('session', t.session, t.exact)}
          {field('exam_type', t.exam, t.exact)}
          {field('contains', t.search, t.any)}
          {invalid && (
            <p className="study-error" role="alert">
              {t.invalid}
            </p>
          )}
          <Button type="submit" disabled={!pending && !params.offset}>
            <Search size={18} />
            {t.apply}
          </Button>
        </form>
      </aside>
      <section className="exam-list" aria-label={t.results}>
        <div className="exam-modes">
          {modes.map((item) => (
            <button
              type="button"
              key={item}
              aria-pressed={item === mode}
              onClick={() => {
                if (item !== mode) {
                  if (!validFilters(draft)) {
                    setInvalid(true)
                    return
                  }
                  apply({ offset: 0, mode: item, filters: draft })
                }
              }}
            >
              {t[item]}
            </button>
          ))}
        </div>
        {restricted && (
          <button
            className="exam-pin"
            type="button"
            onClick={() => apply({ mode, filters: params.filters, offset: 0 })}
          >
            {params.family_id ? t.family : t.single} · {t.clear}
            <X size={15} />
          </button>
        )}
        <p className="exam-coverage">
          {mode === 'latest' ? t.latestNote : mode === 'repeats' ? t.repeatsNote : t.coverage}
        </p>
        {data?.latest && (
          <div className="exam-latest" role="status">
            {data.latest.year && (
              <strong>
                {t.latest} · {data.latest.day ?? data.latest.year}
              </strong>
            )}
            {data.latest.unknown > 0 && (
              <span>
                {t.unknown} · {data.latest.unknown}
              </span>
            )}
          </div>
        )}
        {result.isPending ? (
          <Skeleton label={t.working} />
        ) : result.isError ? (
          <div className="study-state study-box">
            <p role="alert">
              {status === 404 || status === 403
                ? t.denied
                : status === 429
                  ? t.wait
                  : status === 422
                    ? t.invalid
                    : t.failed}
            </p>
            <Button tone="secondary" onClick={() => void result.refetch()}>
              {t.refresh}
            </Button>
          </div>
        ) : empty ? (
          <div className="study-state study-box">
            <FileSearch size={38} />
            <h2 role="status">{t.empty}</h2>
            <p>{t.emptyHint}</p>
            <Button tone="secondary" onClick={() => apply(initial)}>
              {t.reset}
            </Button>
          </div>
        ) : null}
        {data?.questions.map((q) => (
          <QuestionCard
            q={q}
            key={q.id}
            t={t}
            showPaper={
              params.document_version_id
                ? undefined
                : () => apply({ ...initial, document_version_id: q.source.id })
            }
          />
        ))}
        {data?.groups.map((group) => (
          <div className="exam-group" key={group.id}>
            <h2>
              <Layers size={18} />
              {group.label}
            </h2>
            <p>
              {group.sessions} {t.sessions} · {group.first}–{group.last}
            </p>
            {group.examples.map((q) => (
              <QuestionCard key={q.id} q={q} t={t} />
            ))}
            <button
              className="study-link"
              type="button"
              onClick={() => apply({ ...initial, filters: params.filters, family_id: group.id })}
            >
              {t.occurrences}
              <ArrowRight size={16} />
            </button>
          </div>
        ))}
        {data && (params.offset > 0 || data.more) && (
          <div className="study-row exam-pager">
            <Button
              tone="secondary"
              disabled={!params.offset}
              onClick={() => setParams({ ...params, offset: params.offset - limit })}
            >
              <ArrowLeft size={16} />
              {t.previous}
            </Button>
            <span aria-live="polite">
              {t.page} {params.offset / limit + 1}
            </span>
            <Button
              tone="secondary"
              disabled={!data.more || params.offset >= 100000}
              onClick={() => setParams({ ...params, offset: params.offset + limit })}
            >
              {t.next}
              <ArrowRight size={16} />
            </Button>
          </div>
        )}
        {data?.more && params.offset >= 100000 && <p>{t.limited}</p>}
      </section>
    </div>
  )
}
