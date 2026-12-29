import { ApiError, type Session } from '../auth/session'
import { isId } from '../chat/api'

export const maxPdf = 6 * 1024 * 1024
export const limit = 10
export const kinds = ['syllabus', 'exam', 'notes'] as const
export type Kind = (typeof kinds)[number]

function object(value: unknown) {
  if (!value || typeof value !== 'object' || Array.isArray(value))
    throw new Error('Invalid admin response')
  return value as Record<string, unknown>
}

export function documentRow(value: unknown) {
  const row = object(value)
  const { id, document_id, title, kind, revision, review_status, publication_status } = row
  if (
    !isId(id) ||
    !isId(document_id) ||
    typeof title !== 'string' ||
    !title.trim() ||
    (kind !== 'syllabus' && kind !== 'exam' && kind !== 'notes') ||
    typeof revision !== 'number' ||
    !Number.isSafeInteger(revision) ||
    revision < 1 ||
    (review_status !== 'draft' && review_status !== 'approved' && review_status !== 'rejected') ||
    (publication_status !== 'unpublished' &&
      publication_status !== 'published' &&
      publication_status !== 'withdrawn' &&
      publication_status !== 'superseded')
  )
    throw new Error('Invalid admin document')
  return { id, document_id, title, kind, revision, review_status, publication_status } as const
}
export type AdminDocument = ReturnType<typeof documentRow>

export async function readDocuments(session: Session, offset: number, signal: AbortSignal) {
  const row = object(
    await session.adminDocuments(
      AbortSignal.any([signal, AbortSignal.timeout(20000)]),
      new URLSearchParams({ limit: String(limit), offset: String(offset) }),
    ),
  )
  if (
    row.limit !== limit ||
    row.offset !== offset ||
    !Array.isArray(row.items) ||
    row.items.length > limit ||
    typeof row.has_more !== 'boolean' ||
    (row.has_more && row.items.length !== limit)
  )
    throw new Error('Invalid admin list')
  return { items: row.items.map(documentRow), more: row.has_more }
}

export function buildUpload(values: FormData, revision?: AdminDocument) {
  const title = revision?.title ?? String(values.get('title') ?? '').trim()
  const kind = revision?.kind ?? values.get('kind')
  const rights = String(values.get('rights') ?? '').trim()
  const source = String(values.get('source_url') ?? '').trim()
  const file = values.get('file')
  if (
    !title ||
    title.length > 240 ||
    /\p{Cc}/u.test(title + rights) ||
    rights.length < 12 ||
    rights.length > 1000 ||
    (kind !== 'syllabus' && kind !== 'exam' && kind !== 'notes') ||
    (source && !validSource(source))
  )
    throw new ApiError(422)
  if (
    !(file instanceof File) ||
    !file.size ||
    file.size > maxPdf ||
    !/\.pdf$/i.test(file.name) ||
    (file.type && file.type !== 'application/pdf')
  )
    throw new ApiError(415)

  const body = new FormData()
  body.set('title', title)
  body.set('kind', kind)
  body.set('rights', rights)
  if (source) body.set('source_url', source)
  if (revision) body.set('document_id', revision.document_id)
  body.set('file', file.slice(0, file.size, 'application/pdf'), 'document.pdf')
  return body
}

function validSource(value: string) {
  try {
    const url = new URL(value)
    if (
      url.protocol !== 'https:' ||
      url.port ||
      url.username ||
      url.password ||
      url.hash ||
      /[\s\\]/.test(value) ||
      value.length > 2048
    )
      return false
    return (
      !url.search ||
      (url.hostname === 'www.rgpv.ac.in' &&
        url.pathname === '/UC/frm_download_file.aspx' &&
        url.searchParams.size === 1 &&
        url.searchParams.has('Filepath'))
    )
  } catch {
    return false
  }
}

export async function uploadDocument(session: Session, data: FormData, signal: AbortSignal) {
  const row = documentRow(
    await session.adminDocuments(
      AbortSignal.any([signal, AbortSignal.timeout(90000)]),
      undefined,
      data,
    ),
  )
  if (
    row.review_status !== 'draft' ||
    row.publication_status !== 'unpublished' ||
    row.kind !== data.get('kind') ||
    row.title !== data.get('title') ||
    (data.has('document_id') && row.document_id !== data.get('document_id'))
  )
    throw new Error('Unexpected upload receipt')
  return row
}
