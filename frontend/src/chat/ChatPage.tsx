import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  ChevronDown,
  History,
  MessageCircle,
  Pencil,
  Plus,
  Send,
  Trash2,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import type { Session } from '../auth/session'
import type { Language } from '../content'
import { Button, Modal, Skeleton } from '../ui'
import { Exchange } from './Replies'
import { chatText, type Labels } from './strings'
import { problem, useChat } from './useChat'
import './chat.css'

type Model = ReturnType<typeof useChat>
type Props = { chat: Model; t: Labels }

function Sidebar({ chat: c, t }: Props) {
  const [expanded, setExpanded] = useState(false)
  const { list, offset } = c
  return (
    <aside className="chat-sidebar" aria-label={t.history}>
      <div className="chat-side-head">
        <h2>
          <History size={20} />
          {t.history}
        </h2>
        <button
          type="button"
          aria-expanded={expanded}
          aria-controls="chat-list"
          onClick={() => setExpanded(!expanded)}
        >
          {t.history}
          <ChevronDown size={18} />
        </button>
        <Link className="button primary" to="/dashboard">
          <Plus size={17} />
          {t.newChat}
        </Link>
      </div>
      <div id="chat-list" data-open={expanded}>
        {list.isPending ? (
          <Skeleton label={t.loading} />
        ) : list.isError ? (
          <div className="chat-notice">
            <p role="alert">{t[problem(list.error)]}</p>
            <Button tone="secondary" onClick={() => void list.refetch()}>
              {t.retry}
            </Button>
          </div>
        ) : (
          <>
            {!list.data.items.length && <p className="empty-chats">{t.noChats}</p>}
            {list.data.items.map((item) => (
              <button
                className="chat-thread"
                type="button"
                key={item.id}
                disabled={!!c.busy}
                aria-current={item.id === c.active ? 'true' : undefined}
                onClick={() => {
                  if (c.active !== item.id) c.select(item.id)
                  setExpanded(false)
                }}
              >
                <MessageCircle size={17} />
                <span>
                  {item.title}
                  {!item.available && <small>{t.unavailable}</small>}
                </span>
              </button>
            ))}
          </>
        )}
        <div className="chat-pager">
          {offset > 0 && (
            <Button tone="icon" aria-label={t.prev} onClick={() => c.setOffset(offset - 20)}>
              <ArrowLeft size={17} />
            </Button>
          )}
          {list.data?.more && (
            <Button tone="icon" aria-label={t.next} onClick={() => c.setOffset(offset + 20)}>
              <ArrowRight size={17} />
            </Button>
          )}
        </div>
      </div>
    </aside>
  )
}

function Actions({ chat: c, t }: Props) {
  const [action, setAction] = useState<'rename' | 'delete'>()
  const [title, setTitle] = useState('')
  const thread = c.thread
  if (!thread) return null
  const blocked = !!c.busy || !!c.pending
  return (
    <>
      <Button
        tone="icon"
        title={t.rename}
        aria-label={t.rename}
        disabled={blocked}
        onClick={() => {
          setTitle(thread.title)
          setAction('rename')
        }}
      >
        <Pencil size={17} />
      </Button>
      <Button
        tone="icon"
        title={t.delete}
        aria-label={t.delete}
        disabled={blocked}
        onClick={() => setAction('delete')}
      >
        <Trash2 size={17} />
      </Button>
      {action && (
        <Modal
          title={t[action]}
          closeLabel={t.close}
          onDismiss={() => {
            if (!c.busy) setAction(undefined)
          }}
        >
          <form
            className="chat-manage"
            onSubmit={async (e) => {
              e.preventDefault()
              await c.manage(action, title)
              setAction(undefined)
            }}
          >
            {action === 'rename' ? (
              <label>
                {t.title}
                <input
                  required
                  value={title}
                  maxLength={200}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </label>
            ) : (
              <>
                <strong>{thread.title}</strong>
                <p>{t.confirm}</p>
              </>
            )}
            <div className="flex flex-wrap justify-end gap-3">
              <Button tone="secondary" disabled={blocked} onClick={() => setAction(undefined)}>
                {t.cancel}
              </Button>
              <Button
                type="submit"
                className={action === 'delete' ? 'chat-danger' : ''}
                disabled={blocked || (action === 'rename' && !title.trim())}
              >
                {action === 'rename' ? t.save : t.delete}
              </Button>
            </div>
          </form>
        </Modal>
      )}
    </>
  )
}

function Composer({ chat: c, t }: Props) {
  const disabled = !!c.busy || !!c.pending || c.error === 'conflict'
  const count = Array.from(c.question).length
  const canAsk = !disabled && count <= 1500 && /[\p{L}\p{N}]/u.test(c.question)
  return (
    <form
      className="chat-compose"
      onSubmit={(e) => {
        e.preventDefault()
        if (canAsk) void c.ask()
      }}
    >
      <div className="chat-selects">
        <label>
          <BookOpen size={16} />
          <select
            aria-label={t.unit}
            value={c.unitRow?.id ?? ''}
            disabled={disabled}
            onChange={(e) => c.selectUnit(e.target.value)}
          >
            <option value="">{t.all}</option>
            {c.outline?.units.map((unit) => (
              <option value={unit.id} key={unit.id}>
                {t.unit} {unit.number} · {unit.title}
              </option>
            ))}
          </select>
        </label>
        {!!c.unitRow?.topics.length && (
          <label>
            <select
              aria-label={t.topic}
              value={c.topicRow?.id ?? ''}
              disabled={disabled}
              onChange={(e) => c.setTopic(e.target.value)}
            >
              <option value="">{t.allTopics}</option>
              {c.unitRow.topics.map((topic) => (
                <option value={topic.id} key={topic.id}>
                  {topic.title}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <div className="chat-input">
        <textarea
          aria-label={t.question}
          placeholder={t.placeholder}
          rows={2}
          required
          maxLength={3000}
          value={c.question}
          disabled={disabled}
          onChange={(e) => c.setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              if (canAsk) void c.ask()
            }
          }}
        />
        <Button type="submit" aria-label={t.send} title={t.send} disabled={!canAsk}>
          <Send size={19} />
        </Button>
      </div>
      <div className="chat-counter">
        <span>{t.hint}</span>
        <span className={count > 1500 ? 'over' : ''}>{count} / 1500</span>
      </div>
    </form>
  )
}

function ErrorNotice({ chat: c, t }: Props) {
  const key = c.loadError ?? c.error
  if (!key) return null
  return (
    <div className="chat-notice">
      <p role="alert">{t[key]}</p>
      {c.pending && !c.loadError ? (
        <div className="flex gap-2 flex-wrap justify-center">
          <Button onClick={() => void c.ask()} disabled={!!c.busy}>
            {t.uncertain}
          </Button>
          <Button tone="secondary" onClick={c.edit} disabled={!!c.busy}>
            {t.edit}
          </Button>
        </div>
      ) : (
        <Button tone="secondary" onClick={c.reload} disabled={!!c.busy}>
          {t.reload}
        </Button>
      )}
    </div>
  )
}

export default function ChatPage({
  session,
  userId,
  language,
}: {
  session: Session
  userId: string
  language: Language
}) {
  const c = useChat(session, userId)
  const t = chatText[language]
  const body = useRef<HTMLDivElement>(null)
  const last = c.turns.at(-1)?.id
  const ready = c.outline && !c.loadError
  const course = c.outline
  const dashboard = course
    ? `/dashboard?branch=${course.branchId}&semester=${course.semester}&subject=${course.subjectId}&version=${course.id}`
    : '/dashboard'
  useEffect(() => {
    const node = body.current
    if (node && (last || c.busy === 'send')) node.scrollTop = node.scrollHeight
  }, [last, c.busy])
  return (
    <main className="chat-page" id="main">
      <div className="wrap chat-layout">
        <Sidebar chat={c} t={t} />
        <section className="chat-room" aria-label={t.tutor}>
          <div className="chat-heading">
            <div className="chat-avatar">
              <img width="44" height="38" src="/scholar.png" alt="" />
            </div>
            <div className="chat-title">
              <h1>{c.thread?.title ?? t.tutor}</h1>
              <Link to={dashboard}>
                {course ? `${course.code} · ${course.subject} · ${course.scheme}` : t.back}
              </Link>
            </div>
            <Actions key={c.active} chat={c} t={t} />
          </div>
          <div className="chat-body" ref={body}>
            {c.loading ? (
              <Skeleton label={t.loading} />
            ) : (
              !c.loadError && (
                <>
                  {c.log.hasNextPage && (
                    <button
                      type="button"
                      className="earlier"
                      disabled={c.log.isFetchingNextPage || !!c.busy}
                      onClick={async () => {
                        const node = body.current
                        const previous = node?.scrollHeight ?? 0
                        await c.log.fetchNextPage()
                        requestAnimationFrame(() => {
                          if (node) node.scrollTop += node.scrollHeight - previous
                        })
                      }}
                    >
                      {c.log.isFetchingNextPage ? t.loading : t.older}
                    </button>
                  )}
                  {c.thread && !c.thread.available && (
                    <p className="chat-notice" role="status">
                      {t.unavailable}
                    </p>
                  )}
                  {!c.turns.length && !c.busy && !c.error && (!c.active || c.thread?.available) && (
                    <div className="chat-start">
                      <img src="/scholar.png" alt="" width="185" height="148" />
                      <h2>{ready ? t.ready : t.intro}</h2>
                      <p>{ready ? t.prompt : t.welcome}</p>
                      {ready ? (
                        <small>{t.saved}</small>
                      ) : (
                        <Link className="button primary" to="/dashboard">
                          {t.back}
                          <ArrowRight size={17} />
                        </Link>
                      )}
                    </div>
                  )}
                  {c.turns.map((turn) => (
                    <Exchange
                      key={turn.id}
                      t={t}
                      session={session}
                      userId={userId}
                      threadId={c.thread?.id ?? ''}
                      turn={turn}
                      refresh={c.refresh}
                    />
                  ))}
                </>
              )
            )}
            {c.busy === 'send' && (
              <p className="chat-thinking" role="status">
                {t.thinking}
              </p>
            )}
          </div>
          <ErrorNotice t={t} chat={c} />
          {ready && <Composer chat={c} t={t} />}
        </section>
      </div>
    </main>
  )
}
