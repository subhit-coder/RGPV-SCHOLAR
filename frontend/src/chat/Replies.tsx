import { useQuery } from '@tanstack/react-query'
import { BookOpenCheck, FileText, UserRound } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import type { Session } from '../auth/session'
import { Button, Modal, Skeleton } from '../ui'
import { history, type Reply, type Source, type Turn } from './api'
import type { Labels } from './strings'
import { problem } from './useChat'

const AnswerText = lazy(() => import('./Markdown'))

export type Reference = { paperId?: string; source: Source }
type Props = {
  session: Session
  userId: string
  threadId: string
  turn: Turn
  t: Labels
  refresh: () => void
}

function SourceDialog({
  session,
  userId,
  threadId,
  turn,
  t,
  reference,
  close,
  refresh,
}: Props & { reference: Reference; close: () => void }) {
  // Re-read the exact turn under its current permissions before showing original text.
  const view = useQuery({
    queryKey: ['chat', userId, 'source', threadId, turn.id],
    gcTime: 0,
    retry: false,
    networkMode: 'always',
    queryFn: ({ signal }) => history(session, threadId, turn.revision + 1, signal),
  })
  const current = view.data?.turns[0]
  const reply = current?.id === turn.id ? current.reply : null
  const item = reference.paperId
    ? reply?.groups.flatMap((group) => group.papers).find((paper) => paper.id === reference.paperId)
        ?.source
    : reply?.quote
  const original = reference.source
  const verified =
    item &&
    item.id === original.id &&
    item.page === original.page &&
    item.revision === original.revision &&
    item.text === original.text &&
    item.start === original.start &&
    item.end === original.end
  const changed =
    (view.isSuccess && !view.isFetching && !verified) ||
    (view.isError && problem(view.error) === 'gone')
  useEffect(() => {
    if (changed) refresh()
  }, [changed, refresh])
  return (
    <Modal title={t.source} closeLabel={t.close} onDismiss={close}>
      {view.isFetching ? (
        <Skeleton label={t.loading} />
      ) : view.isError ? (
        <div className="chat-notice">
          <p role="alert">{t[problem(view.error)]}</p>
          <Button tone="secondary" onClick={() => void view.refetch()}>
            {t.retry}
          </Button>
        </div>
      ) : !verified ? (
        <p className="chat-notice" role="status">
          {t.changed}
        </p>
      ) : (
        <SourceDetails t={t} reference={{ ...reference, source: item }} />
      )}
    </Modal>
  )
}

export function SourceDetails({ t, reference }: { t: Labels; reference: Reference }) {
  const item = reference.source
  return (
    <div className="source-view">
      <span className="course-code">
        <BookOpenCheck size={18} />
        {t[item.kind]}
      </span>
      <h3>{item.title}</h3>
      <p>
        {t.page} {item.page} · {t.revision} {item.revision}
        {item.unit && (
          <>
            {' '}
            · {t.unit} {item.unit}
          </>
        )}
      </p>
      <h4>{reference.paperId ? t.original : t.exact}</h4>
      <blockquote dir="auto">{item.text}</blockquote>
      {item.start !== undefined && (
        <p>
          {t.range} {item.start + 1}–{item.end}
        </p>
      )}
    </div>
  )
}

export function Steps({ steps }: { steps: string[] }) {
  const numbered = steps.map((step, index) => ({ step, number: index + 1 }))
  return (
    <ol className="solve-steps">
      {numbered.map(({ step, number }) => (
        <li key={number}>{step}</li>
      ))}
    </ol>
  )
}

export function Evidence({
  reply,
  t,
  open,
  steps,
}: {
  steps?: string[]
  reply: Reply
  t: Labels
  open: (reference: Reference) => void
}) {
  const quote = reply.quote
  return (
    <>
      {reply.status !== 'answered' && (
        <strong className="chat-state">
          {reply.status === 'clarification'
            ? t.clarification
            : reply.status === 'partial'
              ? t.partial
              : t.missing}
        </strong>
      )}
      {reply.message && <p dir="auto">{reply.message}</p>}
      {!!reply.groups.length && (
        <div className="chat-records">
          <h4>{t.record}</h4>
          <p>
            {reply.mode === 'latest' ? t.latest : reply.mode === 'repeats' ? t.repeats : t.limited}{' '}
            {reply.more && t.more}
          </p>
          {reply.groups.map((group) => (
            <div key={group.key}>
              {group.family && (
                <strong>
                  {group.family} · {group.count} {t.sessions}
                </strong>
              )}
              {group.papers.map((paper) => (
                <div className="chat-paper" key={paper.id}>
                  <small>
                    {[
                      paper.exam,
                      paper.session,
                      paper.year,
                      paper.marks !== null ? `${paper.marks} ${t.marks}` : null,
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </small>
                  <p dir="auto">
                    <b>{paper.number} </b>
                    {paper.source.text}
                  </p>
                  {paper.id === reply.explained && <small>{t.explained}</small>}
                  <button
                    type="button"
                    className="source-link"
                    onClick={() => open({ paperId: paper.id, source: paper.source })}
                  >
                    <FileText size={16} />
                    {t.source} · {paper.source.title} · {t.page} {paper.source.page}
                  </button>
                </div>
              ))}
            </div>
          ))}
        </div>
      )}
      {quote && (
        <>
          {steps?.length ? (
            <Steps steps={steps} />
          ) : (
            <Suspense fallback={<p>{quote.text}</p>}>
              <AnswerText value={quote.text} />
            </Suspense>
          )}
          <button type="button" className="source-link" onClick={() => open({ source: quote })}>
            <FileText size={16} />
            {t.source} · {quote.title} · {t.page} {quote.page}
          </button>
        </>
      )}
    </>
  )
}

export function Exchange(props: Props) {
  const { t, turn } = props
  const [reference, open] = useState<Reference>()
  return (
    <article className="chat-turn">
      <div className="chat-student">
        <h3>
          <UserRound size={15} />
          {t.you}
          {turn.followUp && <small> · {t.follow}</small>}
        </h3>
        <p dir="auto">{turn.question}</p>
      </div>
      <div className="chat-answer">
        <h3>
          <img width="23" src="/mark.svg" alt="" />
          {t.tutor}
        </h3>
        {turn.reply ? <Evidence reply={turn.reply} t={t} open={open} /> : <p>{t.changed}</p>}
      </div>
      {reference && turn.reply && (
        <SourceDialog {...props} reference={reference} close={() => open(undefined)} />
      )}
    </article>
  )
}
