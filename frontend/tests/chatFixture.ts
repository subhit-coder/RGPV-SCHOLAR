// Academic records, quotes and identities here are synthetic and isolated to tests.
import { key, version } from './catalogFixture'

export const thread = {
  id: key(15),
  syllabus_version_id: version.id,
  title: 'Test discussion',
  revision: 0,
  created_at: '2025-01-01T01:01:01Z',
  updated_at: '2025-01-01T01:01:01Z',
  available: true,
}
export const quote = 'The **sample** value is $x^2$.'
export const citation = {
  title: 'Test reference',
  kind: 'notes',
  page_number: 6,
  document_revision: 3,
  document_version_id: key(16),
  syllabus_version_id: version.id,
  chunk_id: key(17),
  unit_id: key(8),
  unit_number: 1,
  topic_id: null,
  start_char: 42,
  end_char: 42 + Array.from(quote).length,
}
export const answer = {
  request_id: key(18),
  route: 'concept',
  status: 'answered',
  message: null,
  exam_mode: null,
  records: null,
  explained_question_id: null,
  explanation: { answer: quote, status: 'answered', citations: [citation] },
}
export const exam = {
  id: key(19),
  syllabus_version_id: version.id,
  document_version_id: key(20),
  document_revision: 4,
  page_number: 3,
  title: 'Synthetic paper',
  exam_year: 2001,
  marks: '2.50',
  number: '1a',
  question_text: 'Synthetic question text.',
  session_label: 'Test session',
  exam_type: 'Synthetic exam',
}
export const mixed = {
  ...answer,
  route: 'mixed',
  exam_mode: 'latest',
  records: { items: [exam], has_more: false },
  explained_question_id: exam.id,
}
export const missing = {
  ...answer,
  route: 'missing_information',
  status: 'insufficient_evidence',
  message: 'No approved material supports an answer.',
  explanation: null,
}
export function turn(revision: number, question: string, response: unknown = answer) {
  return {
    turn_id: key(100 + revision),
    revision,
    question,
    response,
    created_at: thread.created_at,
    source_changed: false,
    context_turn_id: revision > 1 ? key(99 + revision) : null,
  }
}
