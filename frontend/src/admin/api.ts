import { ApiError, type Session } from '../auth/session'
import { isId } from '../chat/api'

export const maxPdf = 6 * 1024 * 1024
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

export function buildUpload(values: FormData) {
  const title = String(values.get('title') ?? '').trim()
  const kind = values.get('kind')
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
    await session.uploadAcademicPdf(data, AbortSignal.any([signal, AbortSignal.timeout(90000)])),
  )
  if (
    row.review_status !== 'draft' ||
    row.publication_status !== 'unpublished' ||
    row.kind !== data.get('kind') ||
    row.title !== data.get('title') ||
    row.revision !== 1
  )
    throw new Error('Unexpected upload receipt')
  return row
}
