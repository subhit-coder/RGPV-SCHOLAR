import { expect, type Page, test } from '@playwright/test'
import { credentials, fixture, submit } from './authFixture'

const id = '782dcac4-6743-4bfc-b881-bd4bf7dff887'
const syllabus = '782dcac4-6743-4bfc-b881-bd4bf7dff888'
const token = 'a'.repeat(64)
const title = 'Synthetic syllabus review'
const effective = 'Module I: Synthetic source wording'
const corrected = 'Unit I: Synthetic source wording'

async function setup(page: Page, role: 'student' | 'admin' | 'reviewer' | 'uploader') {
  await fixture(page, [role])
  let row = {
    id,
    title,
    kind: 'syllabus',
    revision: 1,
    review_status: role === 'admin' ? 'approved' : 'draft',
    publication_status: 'unpublished',
    page_count: 1,
    pages_checked: role === 'admin' ? 1 : 0,
    review_revision: role === 'admin' ? 6 : 1,
    source_url: null,
    rights: 'Synthetic testing only',
  }
  const calls: { method: string; path: string; payload: unknown }[] = []
  let reviewedText = effective
  let conflict = false
  await page.context().route(/\/v1\/(review|admin)\//, async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const headers = {
      'access-control-allow-origin': 'http://127.0.0.1:5173',
      'access-control-allow-methods': 'GET, POST, PATCH',
      'access-control-allow-headers': 'Authorization, X-Scholar-Client, Content-Type',
      'cache-control': 'no-store',
    }
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers })
    expect(await req.headerValue('authorization')).toBe('Bearer only-in-memory')
    expect(await req.headerValue('cookie')).toBeNull()
    const reply = (json: unknown, status = 200) => route.fulfill({ headers, json, status })
    const { pathname: path, searchParams: params } = url
    const payload = req.postDataJSON()
    calls.push({ method: req.method(), path, payload })
    if (req.method() === 'GET') {
      if (path === '/v1/review/documents')
        return reply({ items: [row], offset: 0, limit: 15, has_more: false })
      if (path === `/v1/review/documents/${id}/pages`) {
        expect(params.get('page_number')).toBe('1')
        return reply({
          items: [
            {
              document_version_id: id,
              page_number: 1,
              raw_text: effective,
              effective_text: reviewedText,
              corrected_text: reviewedText === effective ? null : reviewedText,
              checked_at: row.pages_checked ? '2026-01-01T00:00:00Z' : null,
              review_revision: row.review_revision,
            },
          ],
          offset: 0,
          limit: 1,
          has_more: false,
        })
      }
      if (path === `/v1/admin/versions/${syllabus}/publication`)
        return reply({
          id: syllabus,
          scope_id: syllabus,
          document_version_id: id,
          complete: true,
          status: 'draft',
          scheme: 'Synthetic scheme',
          branch_code: 'AIML',
          semester: 5,
          subject_code: 'AL-501',
          subject_name: 'Operating Systems',
          effective_from: null,
          outline: [],
          outline_token: token,
        })
      return reply({}, 404)
    }
    expect(await req.headerValue('x-scholar-client')).toBe('web')
    if (conflict) {
      conflict = false
      return reply({ detail: 'private diagnostics' }, 409)
    }
    if (path.endsWith('/pages/1')) {
      expect(payload).toEqual({
        review_revision: row.review_revision,
        checked: true,
        corrected_text: corrected,
      })
      reviewedText = corrected
      row = { ...row, pages_checked: 1, review_revision: row.review_revision + 1 }
    } else if (path.endsWith('/approve')) {
      expect(payload).toEqual({
        review_revision: row.review_revision,
        content_verified: true,
        rights_verified: true,
        evidence_reference: 'fixture/reference-001',
      })
      row = { ...row, review_status: 'approved', review_revision: row.review_revision + 1 }
    } else if (path.endsWith('/publish')) {
      expect(payload).toEqual({
        review_revision: row.review_revision,
        syllabus_version_id: syllabus,
        outline_token: token,
        scope_verified: true,
      })
      row = { ...row, publication_status: 'published', review_revision: row.review_revision + 1 }
    } else return reply({}, 404)
    return reply(row)
  })
  return {
    calls,
    conflictOnce: () => {
      conflict = true
    },
  }
}
async function open(page: Page) {
  await page.goto('/login')
  await credentials(page)
  await submit(page)
  await page.getByRole('link', { name: 'Academic review' }).click()
  await page.getByRole('button', { name: new RegExp(title) }).click()
}
test('reviewer checks a page, protects a stale write, and approves without publishing', async ({
  page,
}) => {
  const state = await setup(page, 'reviewer')
  await open(page)
  await expect(page.getByText(effective, { exact: true }).last()).toBeVisible()
  await page.getByLabel('Full corrected page (optional)').fill(corrected)
  await page.getByText('I compared this page with the original PDF.').click()
  state.conflictOnce()
  await page.getByRole('button', { name: 'Record page decision' }).click()
  await expect(page.getByRole('alert')).toContainText('This record changed')
  expect(state.calls.filter((call) => call.method === 'POST')).toHaveLength(1)
  await page.getByRole('button', { name: 'Record page decision' }).click()
  await expect(page.getByText(corrected, { exact: true })).toBeVisible()
  await page.getByLabel('Permission evidence ID').fill('fixture/reference-001')
  await page.getByText('I verified the text and scope.').click()
  await page.getByText('I verified permission to use this material.').click()
  await page.getByRole('button', { name: 'Approve reviewed source' }).click()
  await expect(page.getByText('Approved · 1/1').last()).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Release controls' })).toHaveCount(0)
  expect(state.calls.some((call) => call.path.endsWith('/publish'))).toBe(false)
})

test('release admin must load the exact preview and explicitly confirm publication', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await setup(page, 'admin')
  await open(page)
  await page.getByLabel('Syllabus version ID').fill(syllabus)
  await page.getByRole('button', { name: 'Load current release preview' }).click()
  await expect(page.getByText('Outline structurally complete')).toBeVisible()
  await page.getByRole('button', { name: 'Publish verified version' }).click()
  await expect(page.getByText('Published this verified version.')).toHaveCount(0)
  await page
    .getByText(
      'I checked this preview against the approved source and intend to publish this version.',
    )
    .click()
  await page.getByRole('button', { name: 'Publish verified version' }).click()
  await expect(page.getByText('Published this verified version.')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
})

for (const role of ['student', 'uploader'] as const) {
  test(`${role} cannot open the staff queue by direct URL`, async ({ page }) => {
    const state = await setup(page, role)
    await page.goto('/login')
    await credentials(page)
    await submit(page)
    await expect(page).toHaveURL(/\/account$/)
    await expect(page.getByRole('link', { name: 'Academic review' })).toHaveCount(0)
    await page.goto('/staff')
    await expect(page.getByRole('alert')).toContainText(
      'Reviewer or release administrator access required',
    )
    expect(state.calls).toHaveLength(0)
  })
}
