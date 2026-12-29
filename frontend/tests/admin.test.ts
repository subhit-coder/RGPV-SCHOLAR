import { describe, expect, it } from 'vitest'
import { buildUpload, documentRow } from '../src/admin/api'

const row = {
  id: '77d00631-6309-4886-a863-42f1f502a793',
  document_id: 'aba01702-237e-491d-9baa-e42475e33f1d',
  title: 'QA fixture',
  kind: 'syllabus',
  revision: 1,
  review_status: 'draft',
  publication_status: 'unpublished',
}

function fields() {
  const form = new FormData()
  form.set('title', ' QA paper ')
  form.set('kind', 'exam')
  form.set('rights', 'Fixture permission only')
  form.set('file', new File(['fixture'], 'local-name.pdf', { type: 'application/pdf' }))
  return form
}

describe('authorized PDF upload contract', () => {
  it('uses the expected multipart names and does not reveal the local filename', () => {
    const form = buildUpload(fields())
    expect(Object.fromEntries(form)).toMatchObject({ title: 'QA paper', kind: 'exam' })
    expect((form.get('file') as File).name).toBe('document.pdf')
    expect(form.has('document_id')).toBe(false)
  })

  it('in a revision preserves the original document ID, title and kind', () => {
    const form = buildUpload(fields(), documentRow(row))
    expect(Object.fromEntries(form)).toMatchObject({
      document_id: row.document_id,
      title: row.title,
      kind: row.kind,
    })
    expect(documentRow({ ...row, publication_status: 'superseded' }).publication_status).toBe(
      'superseded',
    )
  })

  it('rejects non-PDFs, empty files, and credential-bearing citations', () => {
    const form = fields()
    form.set('source_url', 'https://someone:secret@example.test/file.pdf')
    expect(() => buildUpload(form)).toThrow(expect.objectContaining({ status: 422 }))
    form.delete('source_url')
    form.set('file', new File([], 'empty.pdf', { type: 'application/pdf' }))
    expect(() => buildUpload(form)).toThrow(expect.objectContaining({ status: 415 }))
    form.set('file', new File(['fixture'], 'picture.png', { type: 'image/png' }))
    expect(() => buildUpload(form)).toThrow(expect.objectContaining({ status: 415 }))
  })
})
