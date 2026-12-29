import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router'
import { ApiError, type Session } from '../auth/session'
import { readOutline } from '../catalog/api'
import { create, history, isId, type RequestTurn, remove, rename, send, threads } from './api'
import type { Labels } from './strings'

const policy = { gcTime: 0, retry: false, networkMode: 'always' } as const
export function problem(error: unknown): keyof Labels {
  if (error instanceof ApiError) {
    switch (error.status) {
      case 403:
        return 'denied'
      case 404:
        return 'gone'
      case 409:
        return 'conflict'
      case 422:
        return 'invalid'
      case 429:
        return 'limit'
    }
  }
  return 'offline'
}

export function useChat(session: Session, userId: string) {
  const location = useLocation()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [active, setActive] = useState<string | undefined>(() =>
    isId(location.state?.thread) ? location.state.thread : undefined,
  )
  const [offset, setOffset] = useState(0)
  const [unit, setUnit] = useState('')
  const [topic, setTopic] = useState('')
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState<'send' | 'rename' | 'delete'>()
  const [error, setError] = useState<keyof Labels>()
  const [pending, setPending] = useState<RequestTurn>()
  const operation = useRef<AbortController | null>(null)
  const client = useQueryClient()
  useEffect(() => () => operation.current?.abort(), [])
  const list = useQuery({
    ...policy,
    queryKey: ['chat', userId, 'list', offset],
    queryFn: ({ signal }) => threads(session, offset, signal),
  })
  const log = useInfiniteQuery({
    ...policy,
    queryKey: ['chat', userId, 'history', active],
    initialPageParam: null as number | null,
    enabled: !!active,
    queryFn: ({ pageParam, signal }) => history(session, active ?? '', pageParam, signal),
    getNextPageParam: (page) => page.before,
  })
  const pages = log.isSuccess ? log.data.pages : []
  const thread = pages[0]?.thread
  const inconsistent = pages.some(
    (p) =>
      p.thread.revision !== thread?.revision ||
      p.thread.available !== thread?.available ||
      p.thread.syllabus_version_id !== thread?.syllabus_version_id,
  )
  const turns = inconsistent ? [] : pages.flatMap((p) => p.turns).reverse()
  const version = active
    ? thread?.available
      ? thread.syllabus_version_id
      : null
    : params.get('version')
  const course = useQuery({
    ...policy,
    queryKey: ['chat', userId, 'outline', version],
    enabled: isId(version),
    queryFn: ({ signal }) => readOutline(session, null, version ?? '', signal),
  })
  const outline = course.isSuccess ? course.data : undefined
  const unitRow = outline?.units.find((item) => item.id === unit)
  const topicRow = unitRow?.topics.find((item) => item.id === topic)
  const loadError = inconsistent
    ? 'conflict'
    : log.error
      ? problem(log.error)
      : version !== null && !isId(version)
        ? 'gone'
        : course.error
          ? problem(course.error)
          : undefined
  const loading = (!!active && log.isPending) || (isId(version) && course.isPending)

  const refresh = useCallback(() => {
    return client.invalidateQueries({ queryKey: ['chat', userId, 'history'] })
  }, [client, userId])
  function reload() {
    setError(pending ? 'lost' : undefined)
    void client.invalidateQueries({ queryKey: ['chat', userId] })
  }
  function choose(id?: string) {
    setActive(id)
    navigate('/chat', { replace: true, state: id ? { thread: id } : null })
  }
  function reset() {
    setUnit('')
    setTopic('')
    setQuestion('')
    setPending(undefined)
    setError(undefined)
  }
  function select(id: string) {
    if (operation.current) return
    reset()
    choose(id)
  }
  function begin(action: NonNullable<typeof busy>) {
    const controller = new AbortController()
    operation.current = controller
    setBusy(action)
    setError(undefined)
    return controller.signal
  }
  function finish() {
    operation.current = null
    setBusy(undefined)
  }
  function updateList() {
    setOffset(0)
    void client.invalidateQueries({ queryKey: ['chat', userId, 'list'] })
  }
  async function ask() {
    if (operation.current || !outline || loadError || (active && !thread) || error === 'conflict')
      return
    const trimmed = question.trim()
    if (!/[\p{L}\p{N}]/u.test(trimmed) || Array.from(trimmed).length > 1500) {
      setError('invalid')
      return
    }
    const signal = begin('send')
    let request = pending
    let existing = thread
    try {
      if (!existing) {
        const title = Array.from(trimmed.replace(/\p{C}|\s+/gu, ' '))
          .slice(0, 80)
          .join('')
          .trim()
        existing = await create(session, outline.id, title, signal)
        if (signal.aborted) return
      }
      request ??= {
        conversation_id: existing.id,
        turn_id: crypto.randomUUID(),
        revision: existing.revision,
        question: trimmed,
        unit_id: unitRow?.id,
        topic_id: topicRow?.id,
      }
      setPending(request)
      await send(session, request, outline.id, signal)
      if (signal.aborted) return
      setQuestion('')
      setPending(undefined)
      if (thread) {
        updateList()
        await refresh()
      }
    } catch (cause) {
      if (signal.aborted) return
      const reason = problem(cause)
      if (reason === 'offline' && request) {
        setPending(request)
        setError('lost')
      } else {
        setPending(undefined)
        if (reason === 'gone' || reason === 'conflict') await refresh()
        if (!signal.aborted) setError(!existing && reason === 'offline' ? 'checkList' : reason)
      }
    } finally {
      if (!signal.aborted) {
        // Never race a newly created thread's empty history against its first append.
        if (!thread) {
          if (existing) choose(existing.id)
          updateList()
        }
        finish()
      }
    }
  }

  async function manage(action: 'rename' | 'delete', title: string) {
    if (operation.current || !thread || pending) return false
    const signal = begin(action)
    try {
      if (action === 'rename') {
        await rename(session, thread, title.trim(), signal)
        if (signal.aborted) return false
        await refresh()
      } else {
        await remove(session, thread, signal)
        if (signal.aborted) return false
        reset()
        choose()
      }
      updateList()
      return true
    } catch (cause) {
      if (!signal.aborted) {
        setError(problem(cause))
        updateList()
        refresh()
      }
      return false
    } finally {
      if (!signal.aborted) finish()
    }
  }

  return {
    offset,
    setOffset,
    list,
    log,
    thread,
    turns,
    version,
    active,
    select,
    outline,
    loading,
    loadError,
    unitRow,
    topicRow,
    selectUnit: (id: string) => {
      setUnit(id)
      setTopic('')
    },
    setTopic,
    question,
    setQuestion,
    busy,
    error,
    ask,
    manage,
    pending,
    refresh,
    reload,
    edit: () => {
      setPending(undefined)
      setError(undefined)
      refresh()
    },
  }
}
