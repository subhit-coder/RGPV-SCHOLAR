import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../src/App'
import { apiOrigin } from '../src/origin'
import { checkHealth } from '../src/status'

function open(path = '/') {
  render(
    <MemoryRouter initialEntries={[path]}>
      <QueryClientProvider client={new QueryClient()}>
        <App />
      </QueryClientProvider>
    </MemoryRouter>,
  )
  return userEvent.setup()
}

beforeEach(() => {
  // jsdom lacks native modal methods. Playwright verifies the real browser interactions.
  if (!HTMLDialogElement.prototype.showModal) {
    HTMLDialogElement.prototype.showModal = function showModal() {
      this.open = true
    }
    HTMLDialogElement.prototype.close = function close() {
      this.open = false
    }
  }
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  document.documentElement.dataset.theme = 'light'
  localStorage.clear()
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('the public overview works without requesting academic or account data', () => {
  const fetcher = vi.fn()
  vi.stubGlobal('fetch', fetcher)
  open()
  expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
  expect(screen.getByRole('button', { name: /Photo Solver/ })).toBeTruthy()
  expect(fetcher).not.toHaveBeenCalled()
})

test('theme and language use local preferences', async () => {
  const user = open()
  await user.click(screen.getByRole('button', { name: /dark mode/ }))
  await user.selectOptions(screen.getByRole('combobox'), 'hi')
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(document.documentElement.lang).toBe('hi')
  expect(screen.getByText('आपके स्टडी टूल्स')).toBeTruthy()
  expect(localStorage.getItem('scholar-language')).toBe('hi')
  expect(localStorage.getItem('scholar-theme')).toBe('dark')
})

test('tool search handles no match, reset, details and return', async () => {
  const user = open()
  await user.click(screen.getByRole('button', { name: 'Find a study tool' }))
  const dialog = within(screen.getByRole('dialog'))
  await user.type(dialog.getByRole('searchbox'), 'zzqq')
  expect(dialog.getByRole('status').textContent).toMatch(/No matching/)
  await user.click(dialog.getByRole('button', { name: 'Clear search' }))
  await user.type(dialog.getByRole('searchbox'), 'EXAM')
  await user.click(dialog.getByRole('button', { name: 'PYQ Explorer' }))
  expect(dialog.getByText(/original paper and page/)).toBeTruthy()
  await user.click(dialog.getByRole('button', { name: 'Study tools' }))
  expect((dialog.getByRole('searchbox') as HTMLInputElement).value).toBe('EXAM')
  await user.click(dialog.getByRole('button', { name: 'Close' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('a missing route offers a working way back', async () => {
  const user = open('/unknown')
  await user.click(screen.getByRole('link', { name: 'Back to home' }))
  expect(screen.getByText('Your study toolkit')).toBeTruthy()
})

test('uses a same-origin path in production and loopback in development', () => {
  expect(apiOrigin('', false)).toBe('')
  expect(apiOrigin(undefined, true)).toBe('http://127.0.0.1:8000')
  expect(apiOrigin('https://study.example.org/')).toBe('https://study.example.org')
})

test.each([
  'not-an-origin',
  'http://study.example.org',
  'https://user:pass@example.org',
  'https://example.org/api',
  'https://example.org/?x=1',
  'file:///tmp',
  'javascript:alert(1)',
])('rejects invalid API origin %s', (value) => {
  expect(() => apiOrigin(value)).toThrow()
})

test.each([
  [503, '{"status":"ok"}'],
  [200, '{}'],
  [200, '<html>offline</html>'],
] as const)('health rejects %s %s', async (status, body) => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(body, { status })))
  await expect(checkHealth(new AbortController().signal)).rejects.toThrow()
})

test('health sends no credentials and requires a positive API response', async () => {
  const fetcher = vi.fn().mockResolvedValue(Response.json({ status: 'ok' }))
  vi.stubGlobal('fetch', fetcher)
  await expect(checkHealth(new AbortController().signal)).resolves.toBe(true)
  expect(fetcher).toHaveBeenCalledWith(
    expect.stringMatching(/\/health\/live$/),
    expect.objectContaining({
      credentials: 'omit',
      cache: 'no-store',
      redirect: 'error',
    }),
  )
})
