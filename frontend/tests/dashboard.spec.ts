import { AxeBuilder } from '@axe-core/playwright'
import { expect, type Page, test } from '@playwright/test'
import { credentials, fixture, password, submit } from './authFixture'
import { alternate, branch, key, list, second, subjects, units, version } from './catalogFixture'

async function setup(page: Page) {
  const auth = await fixture(page)
  const state = {
    empty: false,
    branches: 200,
    outline: 200,
    multiple: false,
    single: false,
    withdraw: false,
    delay: false,
  }
  const requests: string[] = []
  await page.context().route('**/v1/catalog/**', async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const path = url.pathname.replace('/v1/catalog/', '')
    const headers = {
      'access-control-allow-origin': 'http://127.0.0.1:5173',
      'access-control-allow-methods': 'GET',
      'access-control-allow-headers': 'Authorization',
      'cache-control': 'no-store',
    }
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers })
    expect(req.method()).toBe('GET')
    expect(await req.headerValue('authorization')).toBe('Bearer only-in-memory')
    expect(await req.headerValue('cookie')).toBeNull()
    expect(req.url()).not.toContain('only-in-memory')
    const query = url.searchParams
    requests.push(path)
    function respond(json: unknown, status = 200) {
      return route.fulfill({
        headers,
        status,
        json: status === 200 ? json : { detail: 'Hidden diagnostic' },
      })
    }
    if (path === 'branches')
      return respond(
        list(state.empty ? [] : state.multiple ? [branch, second] : [branch]),
        state.branches,
      )
    if (path === 'semesters') {
      expect([branch.id, second.id]).toContain(query.get('branch_id'))
      return respond(list(state.multiple ? [{ number: 4 }, { number: 5 }] : [{ number: 5 }]))
    }
    if (path === 'subjects') {
      expect(query.get('branch_id')).toBe(branch.id)
      return respond(
        list(query.get('semester') === '5' ? subjects.slice(0, state.single ? 1 : 2) : []),
      )
    }
    if (path === 'versions') {
      expect(query.get('branch_id')).toBe(branch.id)
      expect(query.get('semester')).toBe('5')
      expect(subjects.map((s) => s.id)).toContain(query.get('subject_id'))
      return respond(
        list(
          query.get('subject_id') === key(3) && !state.withdraw
            ? state.single
              ? [version]
              : [version, alternate]
            : [],
        ),
      )
    }
    if (path === `versions/${version.id}`) {
      if (state.delay) await new Promise((resolve) => setTimeout(resolve, 500))
      return respond({ ...version, units }, state.outline)
    }
    if (path === `versions/${alternate.id}`) return respond({ ...alternate, units: [] })
    throw new Error('Unexpected catalog request')
  })
  return { auth, requests, state }
}

async function enter(page: Page) {
  await page.goto('/login')
  await credentials(page)
  await submit(page)
  await page.getByRole('link', { name: 'Open dashboard' }).click()
  await expect(page).toHaveURL(/dashboard$/)
}

async function selectVersion(page: Page) {
  await page.getByRole('button', { name: /Sample subject A/ }).click()
  await page.getByLabel('Syllabus version').selectOption(version.id)
}

async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  expect(violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([])
}

test('a new student verifies a numeric signup code before opening the dashboard', async ({
  page,
}) => {
  const { auth, requests, state } = await setup(page)
  auth.options.otp = true
  state.empty = true
  await page.goto('/register')
  if (process.env.SCHOLAR_CAPTURE)
    await page.screenshot({ path: '../.tools/student19-register.png', fullPage: true })
  await credentials(page)
  await page.locator('#confirmation').fill(password)
  await submit(page)
  await expect(page).toHaveURL(/verify-email$/)
  if (process.env.SCHOLAR_CAPTURE)
    await page.screenshot({ path: '../.tools/student19-verify.png', fullPage: true })
  expect(requests).toEqual([])
  await page.locator('#proof').fill('001234')
  await submit(page)
  await expect(page.getByRole('link', { name: 'Open dashboard' })).toBeVisible()
  if (process.env.SCHOLAR_CAPTURE)
    await page.screenshot({ path: '../.tools/student19-account.png', fullPage: true })
  await page.getByRole('link', { name: 'Open dashboard' }).click()
  await expect(page.getByText('No syllabuses published yet')).toBeVisible()
  expect(auth.calls).toEqual(['register', 'verify', 'me'])
  expect(requests).toContain('branches')
  expect(
    await page.evaluate(() =>
      JSON.stringify([localStorage, sessionStorage, history.state, location.href]),
    ),
  ).not.toMatch(/001234|only-in-memory|reader@|OnlyForBrowserFixtures/)
})

test('the syllabus guide opens the only published course for an active account', async ({
  page,
}) => {
  const { state } = await setup(page)
  state.single = true
  await page.goto('/login')
  await credentials(page)
  await submit(page)
  await expect(page).toHaveURL(/account$/)
  await page.getByRole('link', { name: 'Home', exact: true }).click()
  await page.getByRole('button', { name: /Syllabus Guide/ }).click()
  await page.getByRole('dialog').getByRole('link', { name: 'Open dashboard' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByText('Sample topic one')).toBeVisible()
  await expect(page.getByLabel('Syllabus version')).toHaveValue(version.id)
})

test('a protected entry without a cookie never calls the catalog', async ({ page }) => {
  const { auth, requests } = await setup(page)
  await page.goto('/dashboard')
  await expect(page).toHaveURL(/login$/)
  expect(auth.calls).toEqual(['refresh'])
  expect(requests).toEqual([])
})

test('empty catalog, retry, account navigation and logout', async ({ page }) => {
  const { state, requests } = await setup(page)
  state.empty = true
  await enter(page)
  await expect(page.getByText('No syllabuses published yet')).toBeVisible()
  await expect(page.getByLabel('Branch', { exact: true })).toBeDisabled()
  expect(requests.every((path) => path === 'branches')).toBe(true)
  const sources = page.getByRole('region', { name: 'Official RGPV sources' })
  await expect(sources).toContainText('They are not indexed in Scholar AI.')
  const links = sources.getByRole('link')
  await expect(links).toHaveCount(5)
  for (const link of await links.all()) {
    const href = new URL((await link.getAttribute('href')) || '')
    expect(href.protocol).toBe('https:')
    expect(['www.rgpv.ac.in', 'www.rgpvdiploma.in']).toContain(href.hostname)
    await expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(sources).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)

  await accessible(page)
  if (process.env.SCHOLAR_CAPTURE)
    await page.screenshot({ path: '../.tools/dashboard19-empty.png', fullPage: true })
  state.empty = false
  await page.getByRole('button', { name: 'Check again' }).click()
  await expect(page.getByText('Sample subject A')).toBeVisible()
  await expect(sources).toHaveCount(0)
  await page.setViewportSize({ width: 1366, height: 768 })
  await page.getByRole('link', { name: 'My account' }).click()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL(/login$/)
  await page.goBack()
  await expect(page).toHaveURL(/login$/)
  await expect(page.getByText('Sample subject A')).toHaveCount(0)
})

test('choose branch, semester, subject and scheme, search units and clear descendants', async ({
  page,
}) => {
  const { state } = await setup(page)
  state.multiple = true
  await enter(page)
  await expect(page.getByLabel('Semester', { exact: true })).toBeDisabled()
  await page.getByLabel('Branch', { exact: true }).selectOption(branch.id)
  await page.getByLabel('Semester', { exact: true }).selectOption('5')
  await selectVersion(page)
  await expect(page.getByText(/Synthetic course outline/)).toContainText('Revision 3')
  await expect(page.getByText('Sample topic one')).toBeVisible()
  await accessible(page)
  if (process.env.SCHOLAR_CAPTURE)
    await page.screenshot({ path: '../.tools/dashboard19.png', fullPage: true })
  await page.getByRole('button', { name: 'Expand all' }).click()
  await expect(page.getByText('<b>Plain text</b>')).toBeVisible()
  await page.getByRole('button', { name: 'Collapse all' }).click()
  await expect(page.getByText('Sample topic one')).toBeHidden()
  const search = page.getByRole('searchbox')
  await search.fill('खोज')
  await expect(page.getByText('खोज का उदाहरण')).toBeVisible()
  await expect(page.getByText('First test unit')).toHaveCount(0)
  await search.fill('nomatch')
  await page.getByRole('button', { name: 'Clear search' }).click()
  await expect(search).toHaveValue('')
  await page.reload()
  await expect(page.getByText('Sample topic one')).toBeVisible()
  await page.getByLabel('Syllabus version').selectOption(alternate.id)
  await expect(page.getByText(/No units are available/)).toBeVisible()
  await expect(page.getByText('Sample topic one')).toHaveCount(0)
  await page.getByLabel('Semester', { exact: true }).selectOption('4')
  await expect(page.getByText(/No published subjects/)).toBeVisible()
  expect(new URL(page.url()).searchParams.has('subject')).toBe(false)
  await page.getByLabel('Branch', { exact: true }).selectOption(second.id)
  await expect(page.getByLabel('Semester', { exact: true })).toHaveValue('')
  expect([...new URL(page.url()).searchParams.keys()]).toEqual(['branch'])
})

test('reject an edited selection and recover from withdrawal without revealing private errors', async ({
  page,
}) => {
  const { state, requests } = await setup(page)
  await enter(page)
  await page.goto('/dashboard?branch=unknown')
  await expect(page.getByText('This syllabus is unavailable')).toBeVisible()
  await page.getByRole('button', { name: 'Reset selection' }).click()
  state.outline = 404
  await selectVersion(page)
  await expect(page.getByText('This syllabus is unavailable')).toBeVisible()
  await expect(page.getByText('Hidden diagnostic')).toHaveCount(0)
  state.withdraw = true
  await page.getByRole('button', { name: 'Reset selection' }).click()
  await expect(page.getByRole('heading', { name: 'Choose a subject' })).toBeVisible()
  await page.getByRole('button', { name: /Sample subject A/ }).click()
  await expect(page.getByText(/No published subjects/)).toBeVisible()
  expect(requests.some((path) => path.includes('unknown'))).toBe(false)
})

test('a delayed outline cannot overwrite a later selection or survive logout in another tab', async ({
  page,
}) => {
  const { state } = await setup(page)
  state.delay = true
  await enter(page)
  const pending = page.waitForRequest(
    (req) => req.method() === 'GET' && req.url().endsWith(`/${version.id}`),
  )
  await selectVersion(page)
  await pending
  await page.getByLabel('Syllabus version').selectOption(alternate.id)
  await expect(page.getByText(/No units are available/)).toBeVisible()
  const other = await page.context().newPage()
  await other.goto('http://127.0.0.1:5173/account')
  await expect(page.getByText('First test unit')).toHaveCount(0)
  await other.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL(/login$/)
  await expect(page.getByText(/Synthetic course outline/)).toHaveCount(0)
})

test('outage and rate limit allow retry, a revoked session returns to login', async ({ page }) => {
  const { state } = await setup(page)
  state.branches = 503
  await enter(page)
  await expect(page.getByText(/Check your connection/)).toBeVisible()
  state.branches = 429
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByText(/Too many requests/)).toBeVisible()
  state.branches = 401
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page).toHaveURL(/login$/)
  await expect(page.getByText('Hidden diagnostic')).toHaveCount(0)
})

test('small Hindi dark screen keeps the selected syllabus and fits', async ({ page }) => {
  await setup(page)
  await enter(page)
  await selectVersion(page)
  await expect(page.getByText('Sample topic one')).toBeVisible()
  await page.setViewportSize({ width: 320, height: 740 })
  await page.locator('.lang select').selectOption('hi')
  await page.locator('.theme').click()
  await expect(page.getByRole('heading', { name: 'अपना सिलेबस देखें' })).toBeVisible()
  await expect(page.getByText('Sample topic one')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await accessible(page)
  if (process.env.SCHOLAR_CAPTURE)
    await page.screenshot({ path: '../.tools/dashboard19-mobile.png', fullPage: true })
})
