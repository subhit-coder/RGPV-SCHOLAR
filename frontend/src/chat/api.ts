import type { Session } from '../auth/session'

export type Thread = {
  id: string
  title: string
  available: boolean
  revision: number
  syllabus_version_id: string
  updated_at: string
}
export type RequestTurn = {
  conversation_id: string
  turn_id: string
  question: string
  revision: number
  unit_id?: string
  topic_id?: string
}
export type Source = {
  id: string
  title: string
  text: string
  revision: number
  page: number
  kind: 'syllabus' | 'notes' | 'exam'
  unit?: number
  start?: number
  end?: number
}
export type Paper = {
  id: string
  source: Source
  number: string
  session: string
  year: number | null
  marks: string | null
  exam: string
}
type Group = { key: string; family?: string; count?: number; papers: Paper[] }
export type Reply = {
  status: string
  message: string | null
  quote?: Source
  groups: Group[]
  mode: string | null
  more: boolean
  explained?: string
}
export type Turn = {
  id: string
  revision: number
  question: string
  reply: Reply | null
  followUp: boolean
}
export type History = { thread: Thread; turns: Turn[]; before: number | null }

function ensure(valid: unknown): asserts valid {
  if (!valid) throw new Error('Invalid conversation response')
}
function object(value: unknown) {
  ensure(value && typeof value === 'object' && !Array.isArray(value))
  return value as Record<string, unknown>
}
function text(value: unknown) {
  ensure(typeof value === 'string' && value.trim().length)
  return value
}
function integer(value: unknown, min = 0) {
  ensure(typeof value === 'number' && Number.isSafeInteger(value) && value >= min)
  return value
}
export function isId(value: unknown): value is string {
  return typeof value === 'string' && /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i.test(value)
}
function uuid(value: unknown) {
  ensure(isId(value))
  return value
}

export function parseThread(value: unknown, expected?: string): Thread {
  const row = object(value)
  ensure(!expected || expected === row.id)
  ensure(typeof row.available === 'boolean' && Number.isFinite(Date.parse(text(row.updated_at))))
  return {
    id: uuid(row.id),
    title: text(row.title),
    revision: integer(row.revision),
    available: row.available,
    syllabus_version_id: uuid(row.syllabus_version_id),
    updated_at: text(row.updated_at),
  }
}

function source(
  row: Record<string, unknown>,
  version: string,
  excerpt: string,
  kind: Source['kind'],
): Source {
  ensure(row.syllabus_version_id === version)
  return {
    id: uuid(row.document_version_id),
    title: text(row.title),
    text: excerpt,
    revision: integer(row.document_revision, 1),
    page: integer(row.page_number, 1),
    kind,
  }
}

function citation(value: unknown, version: string): Source | undefined {
  if (value === null) return
  const answer = object(value)
  ensure(Array.isArray(answer.citations))
  if (answer.status === 'insufficient_evidence') {
    ensure(answer.answer === null && answer.citations.length === 0)
    return
  }
  ensure(answer.status === 'answered' && answer.citations.length === 1)
  const row = object(answer.citations[0])
  const quote = text(answer.answer)
  const start = integer(row.start_char)
  const end = integer(row.end_char, 1)
  ensure(end - start === Array.from(quote).length && end - start <= 1200)
  ensure(row.kind === 'syllabus' || row.kind === 'notes' || row.kind === 'exam')
  uuid(row.chunk_id)
  uuid(row.unit_id)
  return { ...source(row, version, quote, row.kind), start, end, unit: integer(row.unit_number, 1) }
}

export function paper(value: unknown, version: string): Paper {
  const row = object(value)
  return {
    id: uuid(row.id),
    source: source(row, version, text(row.question_text), 'exam'),
    number: text(row.number),
    session: text(row.session_label),
    exam: text(row.exam_type),
    year: row.exam_year === null ? null : integer(row.exam_year, 1000),
    marks: row.marks === null ? null : text(row.marks),
  }
}

export function parseReply(value: unknown, version: string): Reply {
  const row = object(value)
  const status = text(row.status)
  ensure(
    ['answered', 'partial', 'clarification', 'insufficient_evidence', 'unavailable'].includes(
      status,
    ),
  )
  const message = row.message === null ? null : text(row.message)
  const quote = citation(row.explanation, version)
  const mode = row.exam_mode === null ? null : text(row.exam_mode)
  let groups: Group[] = []
  let more = false
  if (row.records !== null) {
    ensure(mode === 'repeats' || mode === 'latest' || mode === 'questions')
    const page = object(row.records)
    ensure(
      Array.isArray(page.items) && page.items.length <= 20 && typeof page.has_more === 'boolean',
    )
    more = page.has_more
    groups = page.items.map((item): Group => {
      if (mode !== 'repeats') {
        const question = paper(item, version)
        return { key: question.id, papers: [question] }
      }
      const group = object(item)
      ensure(Array.isArray(group.examples) && group.examples.length === 2)
      return {
        key: uuid(group.family_id),
        family: text(group.label),
        count: integer(group.session_count, 2),
        papers: group.examples.map((example) => paper(example, version)),
      }
    })
  }
  const explained = row.explained_question_id == null ? undefined : uuid(row.explained_question_id)
  if (explained) ensure(groups.some((group) => group.papers.some((q) => q.id === explained)))
  ensure(status === 'answered' ? quote || groups.length : message)
  return { status, message, quote, groups, mode, more, explained }
}

function parseTurn(value: unknown, thread: Thread): Turn {
  const row = object(value)
  ensure(typeof row.source_changed === 'boolean')
  const revision = integer(row.revision, 1)
  ensure(revision <= thread.revision)
  return {
    id: uuid(row.turn_id),
    revision,
    question: text(row.question),
    reply:
      row.source_changed || !thread.available
        ? null
        : parseReply(row.response, thread.syllabus_version_id),
    followUp: !!row.context_turn_id,
  }
}

function timed(signal: AbortSignal, ms = 25000) {
  return AbortSignal.any([signal, AbortSignal.timeout(ms)])
}
export async function threads(session: Session, offset: number, signal: AbortSignal) {
  const params = new URLSearchParams({ limit: '20', offset: String(offset) })
  const page = object(await session.chat('conversations', 'GET', timed(signal), params))
  ensure(
    Array.isArray(page.items) &&
      page.items.length <= 20 &&
      page.offset === offset &&
      typeof page.has_more === 'boolean',
  )
  return { items: page.items.map((item) => parseThread(item)), more: page.has_more }
}

export async function history(
  session: Session,
  id: string,
  before: number | null,
  signal: AbortSignal,
): Promise<History> {
  const params = new URLSearchParams({ limit: '5' })
  if (before !== null) params.set('before', String(integer(before, 1)))
  const row = object(
    await session.chat(`conversations/${uuid(id)}/messages`, 'GET', timed(signal), params),
  )
  const thread = parseThread(row.conversation, id)
  ensure(Array.isArray(row.turns) && row.turns.length <= 5)
  const turns = row.turns.map((value) => parseTurn(value, thread))
  let previous = before ?? Infinity
  for (const turn of turns) {
    ensure(turn.revision < previous)
    previous = turn.revision
  }
  const cursor = row.next_before === null ? null : integer(row.next_before, 1)
  ensure(cursor === null || cursor === turns.at(-1)?.revision)
  return { thread, turns, before: cursor }
}

export async function create(
  session: Session,
  version: string,
  title: string,
  signal: AbortSignal,
) {
  const thread = parseThread(
    await session.chat('conversations', 'POST', timed(signal), undefined, {
      title,
      syllabus_version_id: uuid(version),
    }),
  )
  ensure(thread.syllabus_version_id === version && thread.revision === 0 && thread.available)
  return thread
}
export async function rename(session: Session, thread: Thread, title: string, signal: AbortSignal) {
  return parseThread(
    await session.chat(`conversations/${uuid(thread.id)}`, 'PATCH', timed(signal), undefined, {
      title,
      revision: thread.revision,
    }),
    thread.id,
  )
}
export async function remove(session: Session, thread: Thread, signal: AbortSignal) {
  await session.chat(
    `conversations/${uuid(thread.id)}`,
    'DELETE',
    timed(signal),
    new URLSearchParams({ revision: String(thread.revision) }),
  )
}

export async function send(
  session: Session,
  body: RequestTurn,
  version: string,
  signal: AbortSignal,
) {
  const row = object(await session.chat('chat', 'POST', timed(signal, 120000), undefined, body))
  const thread = parseThread(row.conversation, body.conversation_id)
  ensure(thread.syllabus_version_id === version && typeof row.replayed === 'boolean')
  const turn = parseTurn(row.turn, thread)
  ensure(turn.id === body.turn_id)
  return { thread, turn, replayed: row.replayed }
}
