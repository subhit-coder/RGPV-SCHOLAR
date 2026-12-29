import type { Session } from '../auth/session'

type Scope = { branch_id: string; semester: string; subject_id: string }
export type List =
  | { kind: 'branches' }
  | { kind: 'semesters'; branch_id: string }
  | { kind: 'subjects'; branch_id: string; semester: string }
  | ({ kind: 'versions' } & Scope)

export type Choice = { id: string; label: string; code?: string }
type Topic = { id: string; title: string; position: number }
export type Unit = { id: string; title: string; number: number; topics: Topic[] }

function check(ok: unknown): asserts ok {
  if (!ok) throw new Error('Invalid catalog response')
}

function record(value: unknown) {
  check(typeof value === 'object' && value && !Array.isArray(value))
  return value as Record<string, unknown>
}

function text(value: unknown) {
  check(typeof value === 'string' && value.trim())
  return value
}

function id(value: unknown) {
  const key = text(value)
  check(/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(key))
  return key
}

function positive(value: unknown) {
  check(typeof value === 'number' && Number.isSafeInteger(value) && value > 0)
  return value
}

function version(row: Record<string, unknown>, scope: Scope | null) {
  const branch = record(row.branch)
  const subject = record(row.subject)
  const branchId = id(branch.id)
  const subjectId = id(subject.id)
  const semester = positive(row.semester)
  check(semester <= 8)
  if (scope)
    check(
      branch.id === scope.branch_id &&
        subject.id === scope.subject_id &&
        String(positive(row.semester)) === scope.semester,
    )
  const source = record(row.source)
  return {
    id: id(row.id),
    branchId,
    subjectId,
    semester,
    scheme: text(row.scheme),
    subject: text(subject.name),
    code: text(subject.code),
    effective: row.effective_from === null ? null : text(row.effective_from),
    source: {
      title: text(source.title),
      revision: positive(source.revision),
      id: id(source.document_version_id),
    },
  }
}

function choice(value: unknown, list: List): Choice {
  const row = record(value)
  if (list.kind === 'semesters') {
    const number = positive(row.number)
    check(number <= 8)
    return { id: String(number), label: String(number) }
  }
  if (list.kind === 'versions') {
    const item = version(row, list)
    return { id: item.id, label: item.scheme }
  }
  return { id: id(row.id), code: text(row.code), label: text(row.name) }
}

// One deadline covers the whole selector, including additional pages.
export async function readChoices(session: Session, list: List, signal: AbortSignal) {
  const { kind, ...scope } = list
  const deadline = AbortSignal.any([signal, AbortSignal.timeout(20000)])
  const items: Choice[] = []
  const seen = new Set<string>()
  const limit = 100
  for (let offset = 0; offset <= 100000; offset += limit) {
    const query = new URLSearchParams({ ...scope, limit: String(limit), offset: String(offset) })
    const page = record(await session.catalog(kind, query, deadline))
    check(
      page.offset === offset &&
        page.limit === limit &&
        typeof page.has_more === 'boolean' &&
        Array.isArray(page.items) &&
        page.items.length <= limit &&
        (!page.has_more || page.items.length === limit),
    )
    for (const item of page.items) {
      const entry = choice(item, list)
      check(!seen.has(entry.id))
      seen.add(entry.id)
      items.push(entry)
    }
    if (!page.has_more) return items
  }
  throw new Error('Catalog pagination limit reached')
}

function ordered<T>(
  rows: unknown,
  parse: (item: Record<string, unknown>) => T,
  order: (row: T) => number,
) {
  check(Array.isArray(rows))
  let previous = 0
  return rows.map((value) => {
    const item = parse(record(value))
    check(order(item) > previous)
    previous = order(item)
    return item
  })
}

export async function readOutline(
  session: Session,
  scope: Scope | null,
  versionId: string,
  signal: AbortSignal,
) {
  const deadline = AbortSignal.any([signal, AbortSignal.timeout(20000)])
  const row = record(
    await session.catalog(`versions/${id(versionId)}`, new URLSearchParams(), deadline),
  )
  const info = version(row, scope)
  check(info.id === versionId)
  const units: Unit[] = ordered(
    row.units,
    (unit) => ({
      id: id(unit.id),
      number: positive(unit.number),
      title: text(unit.title),
      topics: ordered(
        unit.topics,
        (topic) => ({
          id: id(topic.id),
          position: positive(topic.position),
          title: text(topic.title),
        }),
        (topic) => topic.position,
      ),
    }),
    (unit) => unit.number,
  )
  return { ...info, units }
}

export type Outline = Awaited<ReturnType<typeof readOutline>>

// A stale or edited URL must never silently select a different syllabus.
export function selected(items: Choice[] | undefined, requested: string | null) {
  if (requested !== null) return items?.find((item) => item.id === requested)
  return items?.length === 1 ? items[0] : undefined
}

export function matchingUnits(units: Unit[], input: string) {
  const query = input.trim().normalize().toLowerCase()
  if (!query) return units
  const matches = (title: string) => title.normalize().toLowerCase().includes(query)
  return units.flatMap((unit) => {
    if (matches(unit.title)) return [unit]
    const topics = unit.topics.filter((topic) => matches(topic.title))
    return topics.length ? [{ ...unit, topics }] : []
  })
}
