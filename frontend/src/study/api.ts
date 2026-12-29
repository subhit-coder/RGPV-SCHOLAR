import { ApiError, type Session } from '../auth/session'
import type { Outline } from '../catalog/api'
import { isId, type Paper, paper, parseReply } from '../chat/api'

export const modes = ['questions', 'latest', 'repeats'] as const
export type Mode = (typeof modes)[number]
export const blank = { unit_id: '', year: '', session: '', exam_type: '', marks: '', contains: '' }
export type Filters = typeof blank
export type Params = {
  mode: Mode
  filters: Filters
  offset: number
  family_id?: string
  document_version_id?: string
}
export type Question = Paper & { date: string | null; code: string | null; units: number[] }
export const limit = 10

function check(value: unknown): asserts value {
  if (!value) throw new Error('Invalid study response')
}
function object(value: unknown) {
  check(value && typeof value === 'object' && !Array.isArray(value))
  return value as Record<string, unknown>
}
function count(value: unknown, min = 0) {
  check(typeof value === 'number' && Number.isSafeInteger(value) && value >= min)
  return value
}
function text(value: unknown) {
  check(typeof value === 'string' && value.trim())
  return value
}
function scope(outline: Outline) {
  return {
    branch_id: outline.branchId,
    semester: outline.semester,
    subject_id: outline.subjectId,
    syllabus_version_id: outline.id,
  }
}
function fits(row: Record<string, unknown>, outline: Outline) {
  return Object.entries(scope(outline)).every(([key, value]) => row[key] === value)
}
export function validFilters(f: Filters) {
  return (
    (!f.year || /^[1-9]\d{3}$/.test(f.year)) &&
    (!f.marks || /^\d{1,4}(?:\.\d{1,2})?$/.test(f.marks)) &&
    [f.session, f.exam_type, f.contains].every(
      (v) => Array.from(v.trim()).length <= 160 && !/\p{Cc}/u.test(v),
    )
  )
}
export function selection(outline: Outline, p: Params) {
  check(validFilters(p.filters) && modes.includes(p.mode) && count(p.offset) <= 100000)
  check(!p.filters.unit_id || outline.units.some((u) => u.id === p.filters.unit_id))
  const query = new URLSearchParams()
  for (const [name, value] of Object.entries({
    ...scope(outline),
    ...p.filters,
    limit,
    offset: p.offset,
  })) {
    const s = String(value).trim()
    if (s) query.set(name, s)
  }
  for (const field of ['family_id', 'document_version_id'] as const) {
    const id = p[field]
    if (id) {
      check(isId(id))
      query.set(field, id)
    }
  }
  return query
}
function readQuestion(value: unknown, outline: Outline, p: Params): Question {
  const row = object(value)
  check(fits(row, outline) && Array.isArray(row.unit_ids) && row.unit_ids.length)
  const units = row.unit_ids.map((id) => {
    const unit = outline.units.find((u) => u.id === id)
    check(unit)
    return unit.number
  })
  if (p.filters.unit_id) check(row.unit_ids.includes(p.filters.unit_id))
  if (p.family_id) check(row.family_id === p.family_id)
  if (p.document_version_id) check(row.document_version_id === p.document_version_id)
  const q = paper(row, outline.id)
  if (q.marks !== null) check(/^\d+(?:\.\d{1,2})?$/.test(q.marks))
  if (p.filters.year) check(q.year === Number(p.filters.year))
  if (p.filters.marks) check(q.marks !== null && Number(q.marks) === Number(p.filters.marks))
  return {
    ...q,
    units,
    date: row.session_date === null ? null : text(row.session_date),
    code: row.paper_code === null ? null : text(row.paper_code),
  }
}

export function decodePage(value: unknown, outline: Outline, p: Params) {
  const row = object(value)
  check(
    row.limit === limit &&
      row.offset === p.offset &&
      typeof row.has_more === 'boolean' &&
      Array.isArray(row.items) &&
      row.items.length <= limit &&
      (!row.has_more || row.items.length === limit),
  )
  if (p.mode === 'questions') check(row.coverage === 'verified_records_only')
  let latest = null
  if (p.mode === 'latest') {
    check(row.latest_actual_exam === 'unknown')
    const status = text(row.status)
    check(
      ['latest_verified_year', 'latest_verified_date', 'unknown_year', 'unavailable'].includes(
        status,
      ),
    )
    const year = row.latest_verified_year === null ? null : count(row.latest_verified_year, 1000)
    const day = row.latest_verified_date === null ? null : text(row.latest_verified_date)
    check((status === 'latest_verified_date') === (day !== null))
    check(status.startsWith('latest_verified_') === (year !== null))
    if (!year) check(!row.items.length)
    latest = { year, day, unknown: count(row.unknown_year_papers) }
  }
  const questions: Question[] = []
  const groups = []
  for (const item of row.items) {
    if (p.mode === 'repeats') {
      const group = object(item)
      check(isId(group.family_id) && Array.isArray(group.examples) && group.examples.length === 2)
      const family_id = group.family_id
      const first = count(group.first_year, 1000)
      groups.push({
        id: family_id,
        label: text(group.label),
        first,
        last: count(group.last_year, first),
        sessions: count(group.session_count, 2),
        examples: group.examples.map((q) => readQuestion(q, outline, { ...p, family_id })),
      })
    } else {
      const q = readQuestion(item, outline, p)
      if (latest) check(q.year === latest.year && (!latest.day || q.date === latest.day))
      questions.push(q)
    }
  }
  return { questions, groups, latest, more: row.has_more }
}

export async function readPage(session: Session, outline: Outline, p: Params, signal: AbortSignal) {
  const response = await session.papers(
    p.mode,
    selection(outline, p),
    AbortSignal.any([signal, AbortSignal.timeout(22000)]),
  )
  return decodePage(response, outline, p)
}

const formats = [
  { type: 'image/jpeg', name: /\.jpe?g$/i, signature: [255, 216, 255] },
  { type: 'image/png', name: /\.png$/i, signature: [137, 80, 78, 71, 13, 10, 26, 10] },
  { type: 'image/webp', name: /\.webp$/i, signature: [82, 73, 70, 70] },
]
export async function validateImage(file: File) {
  if (file.size > 8000000) throw new ApiError(413)
  const spec = formats.find((f) => f.type === file.type && f.name.test(file.name))
  if (!spec || !file.size) throw new ApiError(415)
  const bytes = new Uint8Array(await file.slice(0, 12).arrayBuffer())
  if (
    !spec.signature.every((n, i) => bytes[i] === n) ||
    (file.type === 'image/webp' && String.fromCharCode(...bytes.slice(8)) !== 'WEBP')
  )
    throw new ApiError(415)
}

type Receipt = {
  status: 'confirm' | 'choose_question'
  candidates: string[]
  token: string
  expires: number
}
type Unclear = { status: 'crop_required' | 'unreadable' | 'describe_diagram' }
export type Preview = Receipt | Unclear
export function preview(value: unknown): Preview {
  const row = object(value)
  const status = row.status
  if (status === 'crop_required' || status === 'unreadable' || status === 'describe_diagram')
    return { status }
  check(status === 'choose_question' || status === 'confirm')
  const expires = Date.parse(text(row.expires_at))
  check(
    Number.isFinite(expires) &&
      Array.isArray(row.candidates) &&
      row.candidates.length > 0 &&
      row.candidates.length <= 10,
  )
  check((status === 'confirm') === (row.candidates.length === 1))
  const token = text(row.upload_token)
  check(token.length <= 1024 && (row.kind === 'text' || row.kind === 'flow'))
  const candidates = row.candidates.map(text)
  check(candidates.every((c) => Array.from(c).length <= 1500))
  return { status, token, expires, candidates }
}
export function validQuestion(question: string) {
  const q = question.trim()
  return /[\p{L}\p{N}]/u.test(q) && Array.from(q).length <= 1500 && q.split('?').length <= 2
}
export function solveBody(
  outline: Outline,
  receipt: Receipt,
  index: number,
  question: string,
  unit: string,
  topic: string,
  confirmed: boolean,
) {
  if (receipt.expires <= Date.now()) throw new ApiError(404)
  const selected = outline.units.find((u) => u.id === unit)
  if (
    !confirmed ||
    !Number.isSafeInteger(index) ||
    !receipt.candidates[index] ||
    !validQuestion(question) ||
    (unit && !selected) ||
    (topic && !selected?.topics.some((t) => t.id === topic))
  )
    throw new ApiError(422)
  return {
    ...scope(outline),
    confirmed: true,
    question: question.trim(),
    upload_token: receipt.token,
    ...(receipt.candidates.length > 1 ? { question_number: index + 1 } : {}),
    ...(unit ? { unit_id: unit } : {}),
    ...(topic ? { topic_id: topic } : {}),
  }
}
export function solution(value: unknown, version: string) {
  const row = object(value)
  const method = row.method
  check(
    method === 'equation' ||
      method === 'flow' ||
      method === 'academic' ||
      method === 'clarification',
  )
  check(Array.isArray(row.steps))
  const steps = row.steps.map(text)
  const conclusion = row.conclusion === null ? null : text(row.conclusion)
  const reply = method === 'academic' ? parseReply(row.result, version) : null
  if (reply) {
    check(reply.status === row.status)
    if (steps.length)
      check(
        reply.quote &&
          steps.join(' ').replace(/\s+/g, ' ') === reply.quote.text.replace(/\s+/g, ' '),
      )
  } else {
    check(
      row.result === null &&
        conclusion &&
        (method === 'clarification'
          ? row.status === 'clarification'
          : row.status === 'solved' && steps.length),
    )
  }
  return { method, steps, conclusion, reply } as const
}
