import { expect, type Page, test } from '@playwright/test'
import { credentials, fixture, submit } from './authFixture'

const firstId = '77d00631-6309-4886-a863-42f1f502a793'
const groupId = 'aba01702-237e-491d-9baa-e42475e33f1d'
const secondId = '5db91b43-2e59-490e-88a8-3ceceb25e135'
const title = 'QA fixture: previous-year paper'
const rights = 'Test fixture only; no real document.'
const first = {
  id: firstId,
  document_id: groupId,
  title,
  kind: 'exam',
  revision: 1,
  review_status: 'draft',
  publication_status: 'unpublished',
}

async function setup(page: Page, roles = ['admin']) {
  await fixture(page, roles)
  const state = {
    reads: 0,
    writes: [] as string[],
    status: 200,
    failure: 0,
    items: [] as (typeof first)[],
  }
  await page.context().route('**/v1/admin/**', async (route) => {
    const req = route.request()
    const headers = {
      'access-control-allow-origin': 'http://127.0.0.1:5173',
      'access-control-allow-methods': 'GET, POST',
      'access-control-allow-headers': 'Authorization, X-Scholar-Client, Content-Type',
      'cache-control': 'no-store',
    }
    if (req.method() === 'OPTIONS') return route.fulfill({ headers, status: 204 })
    expect(await req.headerValue('authorization')).toBe('Bearer only-in-memory')
    expect(await req.headerValue('cookie')).toBeNull()
    const url = new URL(req.url())
    expect(url.pathname).toBe('/v1/admin/documents')
    const respond = (json: unknown, status = 200) => route.fulfill({ headers, json, status })
    if (req.method() === 'GET') {
      state.reads++
      expect(url.searchParams.get('limit')).toBe('10')
      expect(url.searchParams.get('offset')).toBe('0')
      if (state.status !== 200) return respond({ detail: 'Private diagnostic' }, state.status)
      return respond({ items: state.items, limit: 10, offset: 0, has_more: false })
    }
    expect(req.method()).toBe('POST')
    expect(req.headers()['x-scholar-client']).toBe('web')
    expect(req.headers()['content-type']).toMatch(/^multipart\/form-data; boundary=/)
    const multipart = req.postDataBuffer()?.toString() ?? ''
    expect(multipart).toContain('name="file"; filename="document.pdf"')
    expect(multipart).not.toContain('personal-filename')
    const data = (name: string) =>
      multipart.match(new RegExp(`name="${name}"\\r\\n\\r\\n([^\\r\\n]+)`))?.[1]
    const kind = data('kind')
    expect(kind === 'exam' || kind === 'syllabus').toBe(true)
    expect(data('rights')).toBe(rights)
    state.writes.push(multipart)
    if (state.failure) return respond({ detail: 'Private backend diagnostic' }, state.failure)
    const append = !!data('document_id')
    if (append) expect(data('document_id')).toBe(groupId)
    const receipt = {
      ...first,
      title: data('title'),
      kind: kind as string,
      ...(append ? { id: secondId, revision: 2 } : {}),
    }
    state.items.unshift(receipt as typeof first)
    return respond(receipt, 201)
  })
  return state
}
async function signIn(page: Page) {
  await page.goto('/login')
  await credentials(page)
  await submit(page)
  await expect(page).toHaveURL(/\/account$/)
}
async function file(page: Page, mimeType = 'application/pdf') {
  await page.getByLabel('PDF file').setInputFiles({
    name: 'personal-filename.pdf',
    mimeType,
    buffer: Buffer.from('%PDF-1.7 test fixture'),
  })
}

test('admin signs in, saves a paper, then appends a private revision without a publication request', async ({
  page,
}) => {
  const state = await setup(page)
  await signIn(page)
  await page.getByRole('link', { name: 'Admin uploads' }).click()
  await expect(page.getByText('No documents have been uploaded yet.')).toBeVisible()
  await page.getByLabel('Document title').fill(title)
  await page.getByLabel('Reuse permission reference').fill(rights)
  await file(page)
  await page.getByRole('button', { name: 'Save private draft' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Private draft saved' })).toBeVisible()
  await expect(page.getByText('Review: Draft · Visibility: Unpublished')).toBeVisible()
  await page.getByRole('button', { name: 'Add revision' }).click()
  await expect(page.getByRole('heading', { name: 'Add a revision' })).toBeVisible()
  await page.getByLabel('Reuse permission reference').fill(rights)
  await file(page)
  await page.getByRole('button', { name: 'Save private draft' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Revision 2' })).toBeVisible()
  expect(state.writes).toHaveLength(2)
  expect(state.writes[0]).not.toContain('name="document_id"')
  expect(state.writes[1]).toContain(groupId)
})

test('student cannot open the form, including by typing the URL', async ({ page }) => {
  const state = await setup(page, ['student'])
  await signIn(page)
  await expect(page.getByRole('link', { name: 'Admin uploads' })).toHaveCount(0)
  await page.goto('/admin')
  await expect(page.getByRole('alert')).toContainText('Admin access required')
  await expect(page.getByLabel('PDF file')).toHaveCount(0)
  expect(state.reads).toBe(0)
  expect(state.writes).toHaveLength(0)
})

test('server-side denial overrides a stale admin profile', async ({ page }) => {
  const state = await setup(page)
  state.status = 403
  await signIn(page)
  await page.getByRole('link', { name: 'Admin uploads' }).click()
  await expect(page.getByRole('alert')).toContainText('Admin access required')
  await expect(page.getByLabel('PDF file')).toHaveCount(0)
  expect(state.reads).toBeGreaterThan(0)
})

test('mobile syllabus intake validates file type and reports a duplicate safely', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  const state = await setup(page)
  state.failure = 409
  await signIn(page)
  await page.getByRole('link', { name: 'Admin uploads' }).click()
  await expect(page.getByText('No documents have been uploaded yet.')).toBeVisible()
  await page.getByLabel('Document type').selectOption('syllabus')
  await page.getByLabel('Document title').fill('QA fixture: syllabus')
  await page.getByLabel('Reuse permission reference').fill(rights)
  await file(page, 'image/png')
  await page.getByRole('button', { name: 'Save private draft' }).click()
  await expect(page.getByRole('alert')).toContainText('Choose a non-empty PDF')
  expect(state.writes).toHaveLength(0)
  await file(page)
  await page.getByRole('button', { name: 'Save private draft' }).click()
  await expect(page.getByRole('alert')).toContainText('already be registered')
  await expect(page.getByText('Private backend diagnostic')).toHaveCount(0)
  expect(state.writes[0]).toContain('syllabus')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
})
