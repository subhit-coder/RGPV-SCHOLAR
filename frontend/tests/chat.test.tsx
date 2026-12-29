import { cleanup, render } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Session } from '../src/auth/session'
import { history, isId, parseReply, parseThread, send } from '../src/chat/api'
import AnswerText from '../src/chat/Markdown'
import { key, version } from './catalogFixture'
import { answer, citation, exam, missing, mixed, quote, thread, turn } from './chatFixture'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})
test('answer and exam sources remain distinct in mixed results', () => {
  const data = parseReply(mixed, version.id)
  expect(data.quote?.text).toBe(quote)
  expect(data.groups[0]?.papers[0]?.source.text).toBe(exam.question_text)
  expect(data.groups[0]?.papers[0]?.marks).toBe('2.50')
  expect(data.explained).toBe(exam.id)
  expect(parseReply(missing, version.id).quote).toBeUndefined()
})
test('repeated groups retain both examples and verified session counts', () => {
  const result = parseReply(
    {
      ...answer,
      route: 'pyq',
      explanation: null,
      exam_mode: 'repeats',
      records: {
        has_more: true,
        items: [
          {
            family_id: key(60),
            label: 'Test group',
            session_count: 3,
            examples: [exam, { ...exam, id: key(61), exam_year: 2002 }],
          },
        ],
      },
    },
    version.id,
  )
  expect(result.groups[0]?.papers).toHaveLength(2)
  expect(result.groups[0]?.count).toBe(3)
  expect(result.more).toBe(true)
})
test.each([
  { ...citation, page_number: 0 },
  { ...citation, syllabus_version_id: key(77) },
  { ...citation, end_char: 0 },
  { ...citation, kind: 'html' },
  { ...citation, unit_id: null },
  { ...citation, document_revision: -1 },
])('invalid source is rejected %#', (value) => {
  expect(() =>
    parseReply(
      { ...answer, explanation: { ...answer.explanation, citations: [value] } },
      version.id,
    ),
  ).toThrow('Invalid')
})
test('character offsets use source code points', () => {
  const value = '😀 हिन्दी।'
  const data = parseReply(
    {
      ...answer,
      explanation: {
        ...answer.explanation,
        answer: value,
        citations: [{ ...citation, start_char: 0, end_char: Array.from(value).length }],
      },
    },
    version.id,
  )
  expect(data.quote?.text).toBe(value)
})
test.each([
  null,
  [],
  {},
  { ...answer, explanation: null },
  { ...answer, explanation: { ...answer.explanation, citations: [] } },
  { ...mixed, records: { items: [{ ...exam, syllabus_version_id: key(55) }], has_more: false } },
  { ...mixed, explained_question_id: key(92) },
])('no uncited or mismatched reply %#', (value) => {
  expect(() => parseReply(value, version.id)).toThrow()
})
test('unknown thread and path injection cannot be used', async () => {
  const session = new Session()
  const api = vi.spyOn(session, 'chat')
  expect(isId('../admin')).toBe(false)
  expect(() => parseThread(thread, key(555))).toThrow()
  await expect(history(session, '../admin', null, new AbortController().signal)).rejects.toThrow()
  expect(api).not.toHaveBeenCalled()
})
test('changed or unavailable replies stay hidden even if text is supplied', async () => {
  const session = new Session()
  const original = turn(1, 'Example')
  const api = vi
    .spyOn(session, 'chat')
    .mockResolvedValueOnce({
      conversation: { ...thread, revision: 1 },
      turns: [{ ...original, source_changed: true }],
      next_before: null,
    })
    .mockResolvedValueOnce({
      conversation: { ...thread, revision: 1, available: false },
      turns: [original],
      next_before: null,
    })
  for (const before of [null, 2]) {
    const result = await history(session, thread.id, before, new AbortController().signal)
    expect(result.turns[0]?.reply).toBeNull()
  }
  expect(api.mock.calls[1]?.[3]?.get('before')).toBe('2')
})
test('reject a mismatched receipt and an invalid page cursor', async () => {
  const session = new Session()
  const t = turn(1, 'Test')
  const conversation = { ...thread, revision: 1 }
  vi.spyOn(session, 'chat')
    .mockResolvedValueOnce({ conversation, turn: t, replayed: false })
    .mockResolvedValueOnce({ conversation, turns: [t], next_before: 9 })
  const signal = new AbortController().signal
  await expect(
    send(
      session,
      { conversation_id: thread.id, question: 'Test', revision: 0, turn_id: key(59) },
      version.id,
      signal,
    ),
  ).rejects.toThrow()
  await expect(history(session, thread.id, null, signal)).rejects.toThrow()
})
test('safe formatting includes lists, fenced code and math', () => {
  const { container } = render(
    <AnswerText value={'**Example**\n\n- one\n- two\n\n~~~js\nlet a = 1\n~~~\n\n$x^2$'} />,
  )
  expect(container.querySelector('strong')?.textContent).toBe('Example')
  expect(container.querySelectorAll('li')).toHaveLength(2)
  expect(container.querySelector('pre code')?.textContent).toContain('let a = 1')
  expect(container.querySelector('.katex math')).toBeTruthy()
})
test('drop HTML, links, image loads and untrusted math commands', () => {
  const { container } = render(
    <AnswerText
      value={
        '<script>alert(1)</script>\n\n![bad](https://example.test/x) [test](javascript:alert) $\\href{https://example.test}{x}$ $\\includegraphics{file}$'
      }
    />,
  )
  expect(container.querySelector('a,img,iframe,script,object,style')).toBeNull()
})
