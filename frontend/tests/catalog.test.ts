import { afterEach, expect, test, vi } from 'vitest'
import { Session } from '../src/auth/session'
import { matchingUnits, readChoices, readOutline, selected } from '../src/catalog/api'
import { branch, key, list, scope, units, version } from './catalogFixture'

const signal = () => new AbortController().signal

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
  localStorage.clear()
})

test('no catalog call without a verified account', async () => {
  const fetcher = vi.fn()
  vi.stubGlobal('fetch', fetcher)
  await expect(readChoices(new Session(), { kind: 'branches' }, signal())).rejects.toMatchObject({
    status: 401,
  })
  expect(fetcher).not.toHaveBeenCalled()
})

test('selection uses the complete list and respects requested IDs', () => {
  const choices = [{ id: 'a', label: 'A' }]
  expect(selected(choices, null)).toBe(choices[0])
  expect(selected(choices, 'b')).toBeUndefined()
  expect(selected([...choices, { id: 'b', label: 'B' }], null)).toBeUndefined()
  expect(selected(choices, 'a')).toBe(choices[0])
})

test('read the second page with the same scope and project allowed fields', async () => {
  const session = new Session()
  const items = Array.from({ length: 100 }, (_, i) => ({ ...branch, id: key(i + 100) }))
  const get = vi
    .spyOn(session, 'catalog')
    .mockResolvedValueOnce({ ...list(items), has_more: true })
    .mockResolvedValueOnce({ ...list([{ ...branch, internal: 'discard' }]), offset: 100 })
  const choices = await readChoices(
    session,
    { kind: 'subjects', branch_id: key(2), semester: '2' },
    signal(),
  )
  expect(choices).toHaveLength(101)
  expect(choices.at(-1)).toEqual({ id: branch.id, label: branch.name, code: branch.code })
  expect(get.mock.calls[1]?.[1].toString()).toBe(
    `branch_id=${key(2)}&semester=2&limit=100&offset=100`,
  )
})

test.each([
  list([branch, branch]),
  list([{ ...branch, id: '../admin' }]),
  list([null]),
  { ...list([]), has_more: true },
  { ...list([]), offset: 12 },
  { ...list([]), limit: 25 },
])('invalid selector response fails closed %#', async (page) => {
  const session = new Session()
  vi.spyOn(session, 'catalog').mockResolvedValue(page)
  await expect(readChoices(session, { kind: 'branches' }, signal())).rejects.toThrow(
    'Invalid catalog',
  )
})

test.each([
  { ...version, id: key(99), units },
  { ...version, semester: 1, units },
  { ...version, subject: branch, units },
  { ...version, branch: null, units },
  { ...version, source: {}, units },
  { ...version, units: units.toReversed() },
  { ...version, units: [{ ...units[0], topics: [null] }] },
])('reject wrong scope or malformed outline %#', async (value) => {
  const session = new Session()
  vi.spyOn(session, 'catalog').mockResolvedValue(value)
  await expect(readOutline(session, scope, version.id, signal())).rejects.toThrow('Invalid catalog')
})

test('invalid version ID never becomes a request path', async () => {
  const session = new Session()
  const get = vi.spyOn(session, 'catalog')
  await expect(readOutline(session, scope, '../auth/me', signal())).rejects.toThrow(
    'Invalid catalog',
  )
  expect(get).not.toHaveBeenCalled()
})

test('filtering retains the reviewed order, original positions and full unit matches', () => {
  expect(matchingUnits(units, '  ')).toBe(units)
  expect(matchingUnits(units, 'FIRST test')).toEqual([units[0]])
  expect(matchingUnits(units, 'tOPic tWo')[0]?.topics).toEqual([units[0]?.topics[1]])
  expect(matchingUnits(units, 'उदाहरण')[0]?.number).toBe(2)
  expect(matchingUnits(units, 'zzz')).toEqual([])
  expect(units[0]?.topics).toHaveLength(2)
})

test('a late rejection cannot expire the next signed-in session', async () => {
  vi.useFakeTimers()
  const session = new Session()
  let respond!: (value: Response) => void
  const pending = new Promise<Response>((resolve) => {
    respond = resolve
  })
  const profile = { id: key(1), display_name: null, roles: ['student'], language: 'en' }
  const token = { access_token: 'test-only', expires_in: 600, token_type: 'bearer' }
  const get = vi
    .fn()
    .mockResolvedValueOnce(Response.json(token))
    .mockResolvedValueOnce(Response.json(profile))
    .mockReturnValueOnce(pending)
    .mockResolvedValueOnce(Response.json(token))
    .mockResolvedValueOnce(Response.json({ ...profile, id: key(2) }))
  vi.stubGlobal('fetch', get)
  await session.login('reader@example.test', 'test-only')
  const first = session.catalog('branches', new URLSearchParams(), signal())
  expect(get.mock.calls[2]?.[1]).toMatchObject({
    credentials: 'omit',
    redirect: 'error',
    cache: 'no-store',
    referrerPolicy: 'no-referrer',
  })
  await session.restore()
  respond(new Response(null, { status: 401 }))
  await expect(first).rejects.toMatchObject({ status: 401 })
  expect(session.read()).toMatchObject({ state: 'active', user: { id: key(2) } })
})
