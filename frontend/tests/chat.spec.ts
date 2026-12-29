import { AxeBuilder } from '@axe-core/playwright'
import { expect, type Page, test } from '@playwright/test'
import type { RequestTurn } from '../src/chat/api'
import { credentials, fixture, submit } from './authFixture'
import { branch, key, list, subjects, units, version } from './catalogFixture'
import { answer, missing, mixed, thread, turn } from './chatFixture'

async function setup(page: Page, count = 0) {
  const auth = await fixture(page)
  const calls: RequestTurn[] = []
  const state = {
    present: count > 0,
    conversation: { ...thread, revision: count },
    lose: false,
    conflict: false,
    changed: false,
    blocked: false,
    appendWhenLoadingEarlier: false,
    sourceReads: [] as number[],
    response: answer as unknown,
    turns: Array.from({ length: count }, (_, i) =>
      turn(count - i, `Synthetic question ${count - i}`),
    ),
  }
  await page.context().route(/\/v1\/(conversations|chat|catalog)([/?]|$)/, async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const path = url.pathname
    const method = req.method()
    const headers = {
      'access-control-allow-origin': 'http://127.0.0.1:5173',
      'access-control-allow-methods': 'GET, POST, PATCH, DELETE',
      'access-control-allow-headers': 'Authorization, Content-Type, X-Scholar-Client',
      'cache-control': 'no-store',
    }
    if (method === 'OPTIONS') return route.fulfill({ headers, status: 204 })
    expect(await req.headerValue('authorization')).toBe('Bearer only-in-memory')
    expect(await req.headerValue('cookie')).toBeNull()
    if (method !== 'GET') expect(req.headers()['x-scholar-client']).toBe('web')
    const body = req.postDataJSON()
    const respond = (json: unknown, status = 200) => route.fulfill({ json, headers, status })
    const fail = (status: number) => respond({ detail: 'sensitive server diagnostic' }, status)
    if (state.blocked) return fail(401)
    if (path === '/v1/catalog/branches') return respond(list([branch]))
    if (path === '/v1/catalog/semesters') return respond(list([{ number: 5 }]))
    if (path === '/v1/catalog/subjects') return respond(list(subjects.slice(0, 1)))
    if (path === '/v1/catalog/versions') return respond(list([version]))
    if (path === `/v1/catalog/versions/${version.id}`) return respond({ ...version, units })
    if (path === '/v1/conversations') {
      if (method === 'GET')
        return respond({ ...list(state.present ? [state.conversation] : []), limit: 20 })
      expect(method).toBe('POST')
      expect(body).toEqual({ title: expect.any(String), syllabus_version_id: version.id })
      expect(state.present).toBe(false)
      state.present = true
      state.conversation.title = body.title
      return respond(state.conversation, 201)
    }
    if (!state.present) return fail(404)
    if (path === `/v1/conversations/${thread.id}/messages`) {
      expect(method).toBe('GET')
      const before = Number(url.searchParams.get('before') ?? Infinity)
      if (Number.isFinite(before)) state.sourceReads.push(before)
      if (Number.isFinite(before) && state.appendWhenLoadingEarlier) {
        state.appendWhenLoadingEarlier = false
        state.conversation.revision++
        state.turns.unshift(turn(state.conversation.revision, 'Question from another tab'))
      }
      const rows = state.turns.filter((t) => t.revision < before)
      const turns = rows
        .slice(0, 5)
        .map((t) => (state.changed ? { ...t, source_changed: true, response: null } : t))
      return respond({
        conversation: state.conversation,
        turns,
        next_before: rows.length > 5 ? turns.at(-1)?.revision : null,
      })
    }
    if (path === `/v1/conversations/${thread.id}`) {
      if (method === 'PATCH') {
        expect(body).toEqual({ title: 'Renamed chat', revision: state.conversation.revision })
        state.conversation.revision++
        state.conversation.title = body.title
        return respond(state.conversation)
      }
      expect(method).toBe('DELETE')
      expect(url.searchParams.get('revision')).toBe(String(state.conversation.revision))
      state.present = false
      return route.fulfill({ headers, status: 204 })
    }
    expect(path).toBe('/v1/chat')
    expect(method).toBe('POST')
    expect(body.conversation_id).toBe(thread.id)
    calls.push(body)
    if (state.conflict) return fail(409)
    const existing = state.turns.find((t) => t.turn_id === body.turn_id)
    if (existing)
      return respond({ conversation: state.conversation, turn: existing, replayed: true })
    expect(body.revision).toBe(state.conversation.revision)
    state.conversation.revision++
    const current = {
      ...turn(state.conversation.revision, body.question, state.response),
      turn_id: body.turn_id,
    }
    state.turns.unshift(current)
    if (state.lose) return route.abort()
    return respond({ conversation: state.conversation, turn: current, replayed: false })
  })
  return { state, calls, auth }
}

async function login(page: Page) {
  await page.goto('/login')
  await credentials(page)
  await submit(page)
  await expect(page).toHaveURL(/account$/)
}
async function start(page: Page) {
  await login(page)
  await page.getByRole('link', { name: 'Open dashboard' }).click()
  await page.getByRole('link', { name: 'Ask AI Tutor' }).click()
  await expect(page.getByRole('textbox', { name: 'Ask a question' })).toBeEnabled()
}
async function open(page: Page) {
  await login(page)
  await page.getByRole('link', { name: 'AI Tutor' }).click()
  await page.getByRole('button', { name: 'Test discussion' }).click()
}
async function ask(page: Page, text: string) {
  const input = page.getByRole('textbox', { name: 'Ask a question' })
  await input.fill(text)
  await input.press('Enter')
}
async function audit(page: Page) {
  const result = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  expect(result.violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([])
}
async function capture(page: Page, name: string) {
  if (process.env.SCHOLAR_CAPTURE)
    await page.screenshot({ path: `../.tools/chat20-${name}.png`, fullPage: true })
}

test('start from a syllabus, bind topic, verify the source again, follow up and reload', async ({
  page,
}) => {
  const { state, calls } = await setup(page)
  await start(page)
  await capture(page, 'start')
  await page.getByLabel('Unit', { exact: true }).selectOption(key(8))
  await page.getByLabel('Topic', { exact: true }).selectOption(key(9))
  await ask(page, 'Test topic ko samjhao')
  await expect(page.locator('.katex math')).toHaveCount(1)
  expect(calls[0]).toEqual({
    turn_id: expect.any(String),
    question: 'Test topic ko samjhao',
    revision: 0,
    conversation_id: thread.id,
    unit_id: key(8),
    topic_id: key(9),
  })
  await capture(page, 'reply')
  await expect(page.getByLabel('Unit', { exact: true })).toHaveValue(key(8))
  await expect(page.getByLabel('Topic', { exact: true })).toHaveValue(key(9))
  await audit(page)
  await page.getByRole('button', { name: /View source/ }).click()
  const modal = page.getByRole('dialog')
  await expect(modal).toContainText('Page 6')
  await expect(modal).toContainText('Revision 3')
  await expect(modal).toContainText('**sample**')
  expect(state.sourceReads).toContain(2)
  await capture(page, 'source')
  await page.keyboard.press('Escape')
  await page.getByLabel('Unit', { exact: true }).selectOption('')
  await expect(page.getByLabel('Topic', { exact: true })).toHaveCount(0)
  state.response = missing
  await ask(page, 'और बताओ')
  await expect(page.getByText('Insufficient evidence')).toBeVisible()
  expect(calls[1]).not.toHaveProperty('unit_id')
  expect(calls[1]?.revision).toBe(1)
  expect(calls[1]?.turn_id).not.toBe(calls[0]?.turn_id)
  await page.reload()
  await expect(page.getByText('Insufficient evidence')).toBeVisible()
  expect(
    await page.evaluate(() =>
      JSON.stringify([localStorage, sessionStorage, history.state, location.href]),
    ),
  ).not.toMatch(/samjhao|only-in-memory|बताओ|Test reference/)
})

test('save, replay only the lost turn, rename and confirm deletion', async ({ page }) => {
  const { state, calls } = await setup(page)
  state.lose = true
  await start(page)
  await ask(page, 'Example question')
  await page.getByRole('button', { name: 'Retry same message' }).click()
  await expect(page.getByRole('button', { name: /View source/ })).toHaveCount(1)
  expect(calls).toHaveLength(2)
  expect(calls[1]).toEqual(calls[0])
  await page.getByRole('button', { name: 'Rename chat' }).click()
  await page.getByLabel('Chat title').fill('Renamed chat')
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Renamed chat')
  await page.getByRole('button', { name: 'Delete chat' }).click()
  await page.getByRole('button', { name: 'Cancel' }).click()
  expect(state.present).toBe(true)
  await page.getByRole('button', { name: 'Delete chat' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Delete chat' }).click()
  await expect(page.getByText('No saved chats yet.')).toBeVisible()
  await expect(page.getByRole('article')).toHaveCount(0)
})

test('history in chronological order, revalidation hides a withdrawn quotation', async ({
  page,
}) => {
  const { state } = await setup(page, 7)
  await open(page)
  await expect(page.getByRole('article')).toHaveCount(5)
  await page.getByRole('button', { name: 'Load earlier messages' }).click()
  await expect(page.getByRole('article')).toHaveCount(7)
  await expect(page.getByRole('article').first()).toContainText('Synthetic question 1')
  state.changed = true
  await page
    .getByRole('button', { name: /View source/ })
    .last()
    .click()
  await expect(page.getByText(/source has changed/).first()).toBeVisible()
  await expect(page.getByRole('button', { name: /View source/ })).toHaveCount(0)
  await expect(page.getByText('Original excerpt')).toHaveCount(0)
  await expect(page.locator('.chat-markdown')).toHaveCount(0)
})

test('a conflict requires reload and does not resubmit the question', async ({ page }) => {
  const { state, calls } = await setup(page, 1)
  state.conflict = true
  await open(page)
  await ask(page, 'Question')
  await expect(page.getByRole('alert')).toContainText('Reload')
  await expect(page.getByRole('button', { name: 'Send question' })).toBeDisabled()
  await expect(page.getByText(/sensitive server/)).toHaveCount(0)
  expect(calls).toHaveLength(1)
  await page.getByRole('button', { name: 'Reload chat' }).click()
  await expect(page.getByRole('button', { name: 'Send question' })).toBeEnabled()
  await expect(page.getByRole('textbox', { name: 'Ask a question' })).toHaveValue('Question')
  expect(calls).toHaveLength(1)
})

test('reload restores a coherent chat when a new turn arrives during history pagination', async ({
  page,
}) => {
  const { state, calls } = await setup(page, 7)
  await open(page)
  await expect(page.getByRole('article')).toHaveCount(5)

  state.appendWhenLoadingEarlier = true
  await page.getByRole('button', { name: 'Load earlier messages' }).click()
  await expect(page.getByRole('alert')).toContainText('Reload')
  await expect(page.getByRole('article')).toHaveCount(0)

  await page.getByRole('button', { name: 'Reload chat' }).click()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.getByRole('article').last()).toContainText('Question from another tab')
  expect(calls).toHaveLength(0)
})

test('revocation before opening the source removes private messages', async ({ page }) => {
  const { state } = await setup(page, 1)
  await open(page)
  const source = page.getByRole('button', { name: /View source/ })
  await expect(source).toBeVisible()
  state.blocked = true
  await source.click()
  await expect(page).toHaveURL(/login$/)
  await expect(page.getByRole('article')).toHaveCount(0)
})

test('mixed historical and explanatory results keep different pages and fit Hindi mobile', async ({
  page,
}) => {
  const { state } = await setup(page)
  state.response = mixed
  await start(page)
  await ask(page, 'Explain synthetic paper')
  await expect(page.getByText(/Latest verified records/)).toBeVisible()
  await expect(page.getByText(/2.50 marks/)).toBeVisible()
  await page.getByRole('button', { name: /Synthetic paper/ }).click()
  await expect(page.getByRole('dialog')).toContainText('Page 3')
  await page.keyboard.press('Escape')
  await page.setViewportSize({ width: 320, height: 760 })
  await page.locator('.lang select').selectOption('hi')
  await page.locator('.theme').click()
  await expect(page.getByRole('button', { name: /स्रोत देखें/ })).toHaveCount(2)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await capture(page, 'mobile')
  await audit(page)
  await page.getByRole('button', { name: 'आपकी चैट' }).click()
  await expect(page.getByRole('button', { name: 'Explain synthetic paper' })).toBeVisible()
})

test('a withdrawn syllabus is read-only and a guest cannot enter chat', async ({ page }) => {
  const { state } = await setup(page, 1)
  await page.goto('/chat')
  await expect(page).toHaveURL(/login$/)
  state.conversation.available = false
  await login(page)
  await page.getByRole('link', { name: 'AI Tutor' }).click()
  await page.getByRole('button', { name: /Test discussion/ }).click()
  await expect(page.getByText(/earlier answer is hidden/)).toBeVisible()
  await expect(page.getByRole('textbox')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Delete chat' })).toBeVisible()
})
