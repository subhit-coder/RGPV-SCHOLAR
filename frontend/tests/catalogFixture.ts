// Isolated browser and API fixtures. No test item represents an RGPV record.
export const key = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`
export const branch = { id: key(1), code: 'DEV', name: 'Test branch' }
export const second = { id: key(2), code: 'LAB', name: 'Second branch' }
export const subjects = [
  { id: key(3), code: 'TEST-A', name: 'Sample subject A' },
  { id: key(4), code: 'TEST-B', name: 'Sample subject B' },
]
export const scope = { branch_id: branch.id, semester: '5', subject_id: key(3) }
export const version = {
  id: key(5),
  branch,
  semester: 5,
  subject: subjects[0],
  scheme: 'Test scheme A',
  effective_from: '2024-01-01',
  source: { document_version_id: key(6), title: 'Synthetic course outline', revision: 3 },
}
export const alternate = { ...version, id: key(7), scheme: 'Test scheme B', effective_from: null }
export const units = [
  {
    id: key(8),
    number: 1,
    title: 'First test unit',
    topics: [
      { id: key(9), position: 1, title: 'Sample topic one' },
      { id: key(10), position: 2, title: 'Sample topic two' },
    ],
  },
  {
    id: key(11),
    number: 2,
    title: 'Second test unit',
    topics: [
      { id: key(12), position: 1, title: 'खोज का उदाहरण' },
      { id: key(13), position: 2, title: '<b>Plain text</b>' },
    ],
  },
]
export const list = (items: unknown[]) => ({ items, offset: 0, limit: 100, has_more: false })
