import { AxeBuilder } from '@axe-core/playwright'
import { expect, type Page, test } from '@playwright/test'
import { credentials, fixture, submit } from './authFixture'
import { branch, key, list, subjects, units, version } from './catalogFixture'
import { mixed, quote } from './chatFixture'
import { first, group, latest, pageOf, receipt, second, solved } from './studyFixture'

async function setup(page: Page) {
  await fixture(page)
  const state = {
    requests: [] as URL[],
    uploads: 0,
    solutions: [] as Record<string, unknown>[],
    blocked: false,
    fail: 0,
    paging: false,
    read: receipt() as unknown,
    solve: solved as unknown,
  }
  await page.context().route(/\/v1\/(catalog|pyq|uploads|vision)\//, async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const headers = {
      'access-control-allow-origin': 'http://127.0.0.1:5173',
      'access-control-allow-methods': 'GET, POST',
      'access-control-allow-headers': 'Authorization, X-Scholar-Client, Content-Type',
      'cache-control': 'no-store',
    }
    if (req.method() === 'OPTIONS') return route.fulfill({ headers, status: 204 })
    const respond = (json: unknown, status = 200) => route.fulfill({ headers, json, status })
    const fail = (status: number) => respond({ detail: 'Private backend diagnostic' }, status)
    expect(await req.headerValue('authorization')).toBe('Bearer only-in-memory')
    expect(await req.headerValue('cookie')).toBeNull()
    if (state.blocked) return fail(401)
    const path = url.pathname
    if (path === '/v1/catalog/branches') return respond(list([branch]))
    if (path === '/v1/catalog/semesters') return respond(list([{ number: 5 }]))
    if (path === '/v1/catalog/subjects') return respond(list(subjects.slice(0, 1)))
    if (path === '/v1/catalog/versions') return respond(list([version]))
    if (path === `/v1/catalog/versions/${version.id}`) return respond({ ...version, units })
    if (path.startsWith('/v1/pyq/')) {
      state.requests.push(url)
      expect(req.method()).toBe('GET')
      const params = url.searchParams
      expect(Object.fromEntries(params)).toMatchObject({
        syllabus_version_id: version.id,
        subject_id: key(3),
        semester: '5',
        branch_id: branch.id,
      })
      if (state.fail) return fail(state.fail)
      if (path.endsWith('latest')) return respond(latest)
      if (path.endsWith('repeats')) return respond(pageOf([group]))
      if (params.has('contains') && params.get('contains') === 'missing') return respond(pageOf([]))
      if (state.paging && params.get('offset') === '0')
        return respond(
          pageOf(
            Array.from({ length: 10 }, (_, i) => ({ ...first, id: key(500 + i) })),
            0,
            true,
          ),
        )
      if (params.has('document_version_id') || params.has('year')) return respond(pageOf([first]))
      if (params.get('offset') === '10') return respond(pageOf([second], 10))
      return respond(pageOf([second, first]))
    }
    expect(req.headers()['x-scholar-client']).toBe('web')
    expect(req.method()).toBe('POST')
    if (path === '/v1/uploads/images') {
      state.uploads++
      const data = req.postDataBuffer()?.toString('latin1')
      expect(data).toContain('name="image"; filename="question.png"')
      expect(data).not.toContain('personal-name')
      expect(req.headers()['content-type']).toMatch(/^multipart\/form-data; boundary=/)
      return state.fail ? fail(state.fail) : respond(state.read, 201)
    }
    expect(path).toBe('/v1/vision/solve')
    state.solutions.push(req.postDataJSON())
    return state.fail ? fail(state.fail) : respond(state.solve)
  })
  return state
}
async function open(page: Page, mode: 'PYQ Explorer' | 'Photo Solver') {
  await page.goto('/login')
  await credentials(page)
  await submit(page)
  await page.getByRole('link', { name: 'Open dashboard' }).click()
  await page.getByRole('link', { name: mode }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(mode)
}
async function image(page: Page) {
  const base64 = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = 720
    canvas.height = 280
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('Canvas unavailable')
    ctx.fillStyle = 'white'
    ctx.fillRect(0, 0, 720, 280)
    ctx.fillStyle = 'black'
    ctx.font = '60px serif'
    ctx.fillText('2x + 3 = 11', 196, 160)
    return canvas.toDataURL().split(',')[1] ?? ''
  })
  await page
    .locator('input[type=file]')
    .setInputFiles({
      name: 'personal-name.png',
      mimeType: 'image/png',
      buffer: Buffer.from(base64, 'base64'),
    })
  await expect(page.getByRole('button', { name: 'Read question' })).toBeEnabled()
}
async function capture(page: Page, name: string) {
  if (process.env.SCHOLAR_CAPTURE)
    await page.screenshot({ path: `../.tools/study21-${name}.png`, fullPage: true })
}
async function audit(page: Page) {
  const result = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  expect(result.violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([])
}
test('verified questions, literal filters and one-paper results', async ({ page }) => {
  const state = await setup(page)
  await open(page, 'PYQ Explorer')
  await expect(page.getByText('Marks unknown')).toBeVisible()
  await expect(page.getByText('Synthetic question text.')).toBeVisible()
  await capture(page, 'papers')
  await audit(page)
  await page.getByRole('combobox', { name: 'Unit', exact: true }).selectOption(key(8))
  await page.getByLabel('Year', { exact: true }).fill('2001')
  await page.getByLabel('Marks', { exact: true }).fill('2.50')
  await page.getByLabel('Session', { exact: true }).fill('Test session')
  await page.getByLabel('Exam type').fill('Synthetic exam')
  await page.getByLabel('Question contains').fill('text')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page.getByRole('article')).toHaveCount(1)
  expect(Object.fromEntries(state.requests.at(-1)?.searchParams ?? [])).toMatchObject({
    unit_id: key(8),
    year: '2001',
    session: 'Test session',
    exam_type: 'Synthetic exam',
    marks: '2.50',
    contains: 'text',
  })
  await page.getByRole('button', { name: 'Show this paper' }).click()
  await expect(page.getByRole('button', { name: /Clear selection/ })).toBeVisible()
  await expect
    .poll(() => state.requests.at(-1)?.searchParams.get('document_version_id'))
    .toBe(first.document_version_id)
  await page.getByRole('button', { name: /Clear selection/ }).click()
  await expect(page.getByRole('article')).toHaveCount(2)
})

test('latest coverage, group drill-down, paging and empty records', async ({ page }) => {
  const state = await setup(page)
  state.paging = true
  await open(page, 'PYQ Explorer')
  await page.getByRole('button', { name: 'Next', exact: true }).click()
  await expect(page.getByText('Second test transcription.')).toBeVisible()
  expect(state.requests.at(-1)?.searchParams.get('offset')).toBe('10')
  state.paging = false
  await page.getByRole('button', { name: 'Latest verified' }).click()
  await expect(page.getByText(/Papers without a verified year/)).toContainText('1')
  await page.getByRole('button', { name: 'Repeated questions' }).click()
  await expect(page.getByText(/2 verified sessions/)).toBeVisible()
  await capture(page, 'repeats')
  await page.getByRole('button', { name: 'View all occurrences' }).click()
  await expect(page.getByRole('button', { name: /One repeat group/ })).toBeVisible()
  await expect
    .poll(() => state.requests.at(-1)?.searchParams.get('family_id'))
    .toBe(group.family_id)
  await page.getByLabel('Question contains').fill('missing')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page.getByText('No verified matches')).toBeVisible()
  await expect(page.getByRole('article')).toHaveCount(0)
})
test('a local photo needs explicit reading and confirmation of each correction', async ({
  page,
}) => {
  const state = await setup(page)
  await open(page, 'Photo Solver')
  await image(page)
  expect(state.uploads).toBe(0)
  await page.getByRole('button', { name: 'Read question' }).click()
  const solve = page.getByRole('button', { name: 'Solve question' })
  await expect(solve).toBeDisabled()
  const check = page.getByRole('checkbox')
  await check.check()
  await page.getByLabel('Question text').fill('2x+3 = 11')
  await expect(check).not.toBeChecked()
  await check.check()
  await page.getByRole('combobox', { name: 'Unit', exact: true }).selectOption(key(8))
  await expect(check).not.toBeChecked()
  await page.getByRole('combobox', { name: 'Topic', exact: true }).selectOption(key(9))
  expect(state.solutions).toHaveLength(0)
  await capture(page, 'confirm')
  await check.check()
  await solve.click()
  await expect(page.getByText('x = 4', { exact: true })).toBeVisible()
  await expect(page.getByRole('listitem')).toHaveCount(4)
  expect(state.solutions).toEqual([
    {
      upload_token: 'test-receipt-in-memory',
      confirmed: true,
      question: '2x+3 = 11',
      unit_id: key(8),
      topic_id: key(9),
      branch_id: key(1),
      semester: 5,
      subject_id: key(3),
      syllabus_version_id: key(5),
    },
  ])
  await capture(page, 'solved')
  await audit(page)
  expect(
    await page.evaluate(() =>
      JSON.stringify([localStorage, sessionStorage, history.state, location.href]),
    ),
  ).not.toMatch(/personal-name|test-receipt|2x\+3/)
  await page.getByRole('button', { name: 'Remove image' }).click()
  await expect(page.getByRole('img', { name: 'Question image preview' })).toHaveCount(0)
  await expect(page.getByText('x = 4', { exact: true })).toHaveCount(0)
})
test('multiple questions require a one-based selection and preserve both source references', async ({
  page,
}) => {
  const state = await setup(page)
  state.read = receipt(['One', 'Another question'])
  state.solve = {
    method: 'academic',
    status: 'answered',
    steps: [quote],
    conclusion: null,
    result: mixed,
  }
  await open(page, 'Photo Solver')
  await image(page)
  await page.getByRole('button', { name: 'Read question' }).click()
  await expect(page.getByRole('checkbox')).toHaveCount(0)
  await page.getByRole('combobox', { name: /Choose one question/ }).selectOption('1')
  await expect(page.getByLabel('Question text')).toHaveValue('Another question')
  await page.getByRole('checkbox').check()
  await page.getByRole('button', { name: 'Solve question' }).click()
  await expect(page.getByRole('button', { name: /View source/ })).toHaveCount(2)
  expect(state.solutions[0]?.question_number).toBe(2)
  await page.getByRole('button', { name: /Test reference/ }).click()
  await expect(page.getByRole('dialog')).toContainText('Page 6')
  await expect(page.getByRole('dialog')).toContainText(quote)
})
test('invalid photo, unreadable receipt, expiry and upload retry', async ({ page }) => {
  const state = await setup(page)
  await open(page, 'Photo Solver')
  await page
    .locator('input[type=file]')
    .setInputFiles({ name: 'bad.png', mimeType: 'image/png', buffer: Buffer.from('<svg/>') })
  await expect(page.getByRole('alert')).toContainText('valid still')
  expect(state.uploads).toBe(0)
  await image(page)
  const read = page.getByRole('button', { name: 'Read question' })
  state.read = { status: 'unreadable' }
  await read.click()
  await expect(page.getByRole('status')).toContainText('hard to read')
  state.read = receipt(['One'], Date.now() - 1000)
  await read.click()
  await expect(page.getByRole('status')).toContainText('expired')
  state.read = receipt()
  await page.getByRole('button', { name: 'Read image again' }).click()
  await page.getByRole('checkbox').check()
  state.fail = 404
  await page.getByRole('button', { name: 'Solve question' }).click()
  await expect(page.getByRole('status')).toContainText('expired')
  await expect(page.getByText('Private backend diagnostic')).toHaveCount(0)
})

test('protected entry, no invented course and revoked session', async ({ page }) => {
  const state = await setup(page)
  await page.goto('/photo')
  await expect(page).toHaveURL(/login$/)
  await open(page, 'PYQ Explorer')
  await page.goto('/pyq?version=unknown')
  await expect(page.getByText('Choose a published syllabus')).toBeVisible()
  state.fail = 429
  await page.goto(`/pyq?version=${version.id}`)
  await expect(page.getByRole('alert')).toContainText('wait')
  state.blocked = true
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page).toHaveURL(/login$/)
})
test('Hindi and dark mobile layout fits for both tools', async ({ page }) => {
  await setup(page)
  await open(page, 'PYQ Explorer')
  await page.setViewportSize({ width: 320, height: 760 })
  await page.locator('.lang select').selectOption('hi')
  await page.locator('.theme').click()
  await expect(page.getByText('Synthetic question text.')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await capture(page, 'phone')
  await audit(page)
  await page.getByRole('link', { name: 'फोटो से हल' }).click()
  await expect(page.getByRole('button', { name: /फोटो चुनें/ })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await audit(page)
})
