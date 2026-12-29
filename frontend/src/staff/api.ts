import type { Session } from '../auth/session'
import { isId } from '../chat/api'

export function record(value: unknown) {
  if (!value || typeof value !== 'object' || Array.isArray(value))
    throw new Error('Invalid review response')
  return value as Record<string, unknown>
}

function text(value: unknown) {
  if (typeof value !== 'string') throw new Error('Invalid review text')
  return value
}

function integer(value: unknown, min = 0) {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < min)
    throw new Error('Invalid review value')
  return value
}

export function key(value: unknown) {
  if (!isId(value)) throw new Error('Invalid review ID')
  return value
}

export function documentRow(value: unknown) {
  const row = record(value)
  const kind = row.kind
  const state = row.review_status
  const visibility = row.publication_status
  if (kind !== 'exam' && kind !== 'notes' && kind !== 'syllabus') throw new Error('Invalid kind')
  if (state !== 'draft' && state !== 'approved' && state !== 'rejected')
    throw new Error('Invalid state')
  if (
    visibility !== 'draft' &&
    visibility !== 'unpublished' &&
    visibility !== 'published' &&
    visibility !== 'withdrawn' &&
    visibility !== 'superseded'
  )
    throw new Error('Invalid visibility')
  const total = integer(row.page_count, 1)
  const checked = integer(row.pages_checked)
  if (total > 500 || checked > total) throw new Error('Invalid page count')
  return {
    id: key(row.id),
    title: text(row.title),
    kind,
    state,
    visibility,
    total,
    checked,
    revision: integer(row.revision, 1),
    review: integer(row.review_revision),
    rights: text(row.rights),
    source: row.source_url === null ? null : text(row.source_url),
  } as const
}
export type ReviewDocument = ReturnType<typeof documentRow>
export const limit = 15

function list<T>(value: unknown, parser: (item: unknown) => T, offset: number, cap: number) {
  const row = record(value)
  if (
    !Array.isArray(row.items) ||
    row.offset !== offset ||
    row.limit !== cap ||
    row.items.length > cap ||
    typeof row.has_more !== 'boolean' ||
    (row.has_more && row.items.length !== cap)
  )
    throw new Error('Invalid review list')
  return { items: row.items.map(parser), more: row.has_more }
}

const deadline = (signal: AbortSignal) => AbortSignal.any([signal, AbortSignal.timeout(20000)])
export const pager = (cap: number, offset = 0) =>
  new URLSearchParams({ limit: String(cap), offset: String(offset) })
export async function documents(
  session: Session,
  filter: string,
  offset: number,
  signal: AbortSignal,
) {
  const params = pager(limit, offset)
  if (filter) params.set('review_status', filter)
  return list(
    await session.review('review/documents', 'GET', deadline(signal), params),
    documentRow,
    offset,
    limit,
  )
}

export async function page(session: Session, id: string, number: number, signal: AbortSignal) {
  const params = pager(1)
  params.set('page_number', String(number))
  return (
    list(
      await session.review(`review/documents/${key(id)}/pages`, 'GET', deadline(signal), params),
      (value) => {
        const row = record(value)
        if (row.document_version_id !== id || row.page_number !== number)
          throw new Error('Wrong source page')
        return {
          raw: text(row.raw_text),
          effective: text(row.effective_text),
          correction: row.corrected_text === null ? null : text(row.corrected_text),
          checked: row.checked_at !== null,
          review: integer(row.review_revision),
        }
      },
      0,
      1,
    ).items[0] ?? null
  )
}

function outlineRows(value: unknown) {
  if (!Array.isArray(value)) throw new Error('Invalid review outline')
  return value.map((item) => {
    const row = record(item)
    if (!Array.isArray(row.topics)) throw new Error('Missing topics')
    return {
      id: key(row.id),
      title: text(row.title),
      number: integer(row.number, 1),
      topics: row.topics.map((value) => {
        const topic = record(value)
        return { id: key(topic.id), title: text(topic.title), position: integer(topic.position, 1) }
      }),
    }
  })
}

export async function preview(session: Session, id: string, signal: AbortSignal) {
  const row = record(
    await session.review(`admin/versions/${key(id)}/publication`, 'GET', deadline(signal)),
  )
  if (
    row.id !== id ||
    typeof row.complete !== 'boolean' ||
    typeof row.outline_token !== 'string' ||
    !/^[a-f0-9]{64}$/.test(row.outline_token)
  )
    throw new Error('Invalid publication preview')
  return {
    id,
    token: row.outline_token,
    complete: row.complete,
    scheme: text(row.scheme),
    branch: text(row.branch_code),
    semester: integer(row.semester, 1),
    subject: text(row.subject_name),
    subjectCode: text(row.subject_code),
    effective: row.effective_from === null ? null : text(row.effective_from),
    source: row.document_version_id === null ? null : key(row.document_version_id),
    status: text(row.status),
    outline: outlineRows(row.outline),
  }
}

export async function versionRecord(session: Session, id: string, signal: AbortSignal) {
  const params = pager(1)
  params.set('id', key(id))
  const row = list(
    await session.review('admin/versions', 'GET', deadline(signal), params),
    record,
    0,
    1,
  ).items[0]
  if (!row || row.id !== id) throw new Error('Unknown draft')
  return {
    id,
    revision: integer(row.revision, 1),
    status: text(row.status),
    source: row.document_version_id,
  }
}

type Action = 'approve' | 'reject' | 'reopen' | 'publish' | 'withdraw' | `pages/${number}`
export async function decide(
  session: Session,
  doc: ReviewDocument,
  action: Action,
  data: object,
  signal: AbortSignal,
) {
  const group = action === 'publish' || action === 'withdraw' ? 'admin' : 'review'
  const receipt = documentRow(
    await session.review(
      `${group}/documents/${key(doc.id)}/${action}`,
      'POST',
      deadline(signal),
      undefined,
      { ...data, review_revision: doc.review },
    ),
  )
  if (receipt.id !== doc.id || receipt.review <= doc.review) throw new Error('Wrong review receipt')
  return receipt
}

export async function saveSource(session: Session, id: string, signal: AbortSignal) {
  const pdf = await session.staffSource(key(id), deadline(signal))
  if (!(pdf instanceof Blob) || pdf.type.split(';')[0] !== 'application/pdf')
    throw new Error('Invalid attachment')
  const url = URL.createObjectURL(pdf)
  const link = document.createElement('a')
  link.href = url
  link.download = `scholar-review-${key(id)}.pdf`
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
