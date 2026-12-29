import { File as NodeFile } from 'node:buffer'
import { expect, test } from 'vitest'
import {
  blank,
  decodePage,
  preview,
  selection,
  solution,
  solveBody,
  validateImage,
  validFilters,
} from '../src/study/api'
import { key } from './catalogFixture'
import { answer, mixed, quote } from './chatFixture'
import { course, first, group, latest, pageOf, receipt, solved } from './studyFixture'

const params = { mode: 'questions' as const, filters: blank, offset: 0 }
test('send exact literal filters, decimal marks and scope without empty keys', () => {
  const query = selection(course, {
    ...params,
    filters: { ...blank, marks: '0', session: '  test ', contains: '%_& +', unit_id: key(8) },
  })
  expect(Object.fromEntries(new URLSearchParams(query.toString()))).toEqual({
    marks: '0',
    session: 'test',
    contains: '%_& +',
    unit_id: key(8),
    subject_id: key(3),
    branch_id: key(1),
    semester: '5',
    syllabus_version_id: course.id,
    limit: '10',
    offset: '0',
  })
  expect(validFilters({ ...blank, marks: '9999.99' })).toBe(true)
})
test.each([
  { marks: '-1' },
  { marks: '0.001' },
  { marks: '1e2' },
  { marks: '10000' },
  { year: '0999' },
  { year: '202' },
  { session: '\na' },
  { exam_type: 'A'.repeat(161) },
])('invalid filters are rejected %#', (bad) =>
  expect(validFilters({ ...blank, ...bad })).toBe(false),
)
test('reject impossible unit and page', () => {
  expect(() => selection(course, { ...params, filters: { ...blank, unit_id: key(987) } })).toThrow()
  expect(() => selection(course, { ...params, offset: 100001 })).toThrow()
})
test.each([
  { unit_ids: [] },
  { unit_ids: [key(91)] },
  { semester: 6 },
  { subject_id: key(90) },
  { branch_id: null },
  { syllabus_version_id: key(99) },
  { marks: 'xyz' },
  { page_number: 0 },
  { document_version_id: '../other' },
])('reject out of scope record %#', (bad) => {
  expect(() => decodePage(pageOf([{ ...first, ...bad }]), course, params)).toThrow()
})
test('unknowns and zero marks stay distinct', () => {
  const result = decodePage(pageOf([{ ...first, marks: '0.00', exam_year: null }]), course, params)
  expect(result.questions[0]).toMatchObject({ marks: '0.00', year: null, units: [1], date: null })
  expect(decodePage(latest, course, { ...params, mode: 'latest' }).questions[0]?.marks).toBeNull()
})
test('only matching verified latest and grouped examples can be rendered', () => {
  expect(() =>
    decodePage({ ...latest, latest_actual_exam: 'known' }, course, { ...params, mode: 'latest' }),
  ).toThrow()
  expect(() =>
    decodePage({ ...latest, latest_verified_year: 2003 }, course, { ...params, mode: 'latest' }),
  ).toThrow()
  expect(
    decodePage(pageOf([group]), course, { ...params, mode: 'repeats' }).groups[0]?.sessions,
  ).toBe(2)
  expect(() =>
    decodePage(pageOf([{ ...group, family_id: key(65) }]), course, { ...params, mode: 'repeats' }),
  ).toThrow()
})

test('file selection checks size, signature and MIME before upload', async () => {
  const png = [137, 80, 78, 71, 13, 10, 26, 10]
  const image = (name: string, bytes: number[], type = 'image/png') =>
    new NodeFile([new Uint8Array(bytes)], name, { type }) as unknown as File
  await expect(validateImage(image('test.PNG', png))).resolves.toBeUndefined()
  await expect(
    validateImage(image('test.jpg', [255, 216, 255], 'image/jpeg')),
  ).resolves.toBeUndefined()
  await expect(
    validateImage(image('test.webp', [82, 73, 70, 70, 0, 0, 0, 0, 87, 69, 66, 80], 'image/webp')),
  ).resolves.toBeUndefined()
  await expect(validateImage(image('test.png', [60, 62]))).rejects.toMatchObject({ status: 415 })
  await expect(validateImage(image('test.jpeg', png))).rejects.toMatchObject({ status: 415 })
  await expect(validateImage({ size: 8000001 } as File)).rejects.toMatchObject({ status: 413 })
})
test.each([
  { upload_token: null },
  { kind: 'script' },
  { candidates: [] },
  { expires_at: 'invalid' },
  { status: 'choose_question' },
])('incomplete receipt fails closed %#', (bad) =>
  expect(() => preview({ ...receipt(), ...bad })).toThrow(),
)
test('corrections use the original one-based candidate and current scope', () => {
  const item = preview(receipt(['first', 'second']))
  if (!('token' in item)) throw new Error('missing receipt')
  expect(solveBody(course, item, 1, '  edited ', key(8), key(9), true)).toEqual({
    branch_id: key(1),
    subject_id: key(3),
    syllabus_version_id: key(5),
    semester: 5,
    unit_id: key(8),
    topic_id: key(9),
    question_number: 2,
    confirmed: true,
    question: 'edited',
    upload_token: item.token,
  })
  expect(() => solveBody(course, item, 1, 'ok', '', '', false)).toThrow()
  expect(() => solveBody(course, item, 0, 'ok', key(8), key(12), true)).toThrow()
  expect(() => solveBody(course, item, 2, 'ok', '', '', true)).toThrow()
  expect(() => solveBody(course, item, 0, 'two? questions?', '', '', true)).toThrow()
  expect(() => solveBody(course, { ...item, expires: 0 }, 0, 'ok', '', '', true)).toThrow()
})
test('local and cited answers preserve their evidence', () => {
  expect(solution(solved, course.id).steps).toHaveLength(4)
  const result = {
    method: 'academic',
    status: 'answered',
    steps: [quote],
    conclusion: null,
    result: mixed,
  }
  expect(solution(result, course.id).reply?.groups).toHaveLength(1)
  expect(() =>
    solution({ ...result, result: answer, steps: ['not the original'] }, course.id),
  ).toThrow()
  expect(() => solution({ ...result, result: null }, course.id)).toThrow()
})
