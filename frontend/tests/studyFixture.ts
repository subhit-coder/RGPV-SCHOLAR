// Synthetic records for isolated validation and browser tests only.
import { branch, key, subjects, units, version } from './catalogFixture'
import { exam } from './chatFixture'

export const course = {
  id: version.id,
  subject: 'Sample subject A',
  subjectId: key(3),
  code: 'TEST-A',
  branchId: branch.id,
  semester: 5,
  scheme: version.scheme,
  effective: version.effective_from,
  source: {
    title: version.source.title,
    revision: version.source.revision,
    id: version.source.document_version_id,
  },
  units,
}

export const first = {
  ...exam,
  semester: 5,
  branch_id: branch.id,
  subject_id: subjects[0]?.id,
  unit_ids: [key(8)],
  session_date: null,
  paper_code: null,
  family_id: key(70),
  family_label: 'Sample group',
}
export const second = {
  ...first,
  id: key(71),
  exam_year: 2002,
  session_label: 'Second session',
  marks: null,
  page_number: 4,
  document_version_id: key(72),
  title: 'Second synthetic paper',
  question_text: 'Second test transcription.',
}

export const group = {
  family_id: key(70),
  label: 'Sample group',
  first_year: 2001,
  last_year: 2002,
  session_count: 2,
  examples: [second, first],
}
export const pageOf = (items: unknown[], offset = 0, has_more = false) => ({
  items,
  offset,
  limit: 10,
  has_more,
  coverage: 'verified_records_only',
})
export const latest = {
  ...pageOf([second]),
  status: 'latest_verified_year',
  latest_verified_year: 2002,
  latest_verified_date: null,
  latest_actual_exam: 'unknown',
  unknown_year_papers: 1,
}
export const receipt = (items = ['2x + 3 = 11'], expires = Date.now() + 600000) => ({
  status: items.length > 1 ? 'choose_question' : 'confirm',
  kind: 'text',
  candidates: items,
  upload_token: 'test-receipt-in-memory',
  expires_at: new Date(expires).toISOString(),
  message: 'Test only',
})
export const solved = {
  method: 'equation',
  status: 'solved',
  conclusion: 'x = 4',
  result: null,
  steps: [
    'Collect x terms on the left and constants on the right. (2 − (0))x = 11 − (3).',
    'Simplify to 2x = 8.',
    'Divide both sides by 2. This gives x = 4.',
    'Substitute 4 into the original equation. Both sides equal 11.',
  ],
}
