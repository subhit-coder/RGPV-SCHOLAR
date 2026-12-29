import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useSearchParams } from 'react-router'
import { ApiError, type Session } from '../auth/session'
import { type List, readChoices, readOutline, selected } from './api'

const policy = {
  gcTime: 0,
  retry: false,
  networkMode: 'always',
} as const

function useChoices(session: Session, userId: string, list: List | null, requested: string | null) {
  const query = useQuery({
    ...policy,
    queryKey: ['catalog', userId, list],
    enabled: !!list,
    queryFn: ({ signal }) => {
      if (!list) throw new Error('Missing catalog scope')
      return readChoices(session, list, signal)
    },
  })
  // Drop results on a failed revalidation, including a newly withdrawn version.
  const items = query.isSuccess && list ? query.data : undefined
  const value = selected(items, requested)
  return {
    items,
    value,
    error: query.error,
    loading: !!list && query.isPending,
    stale: !!items && requested !== null && !value,
    empty: items?.length === 0,
  }
}

export function useCatalog(session: Session, userId: string) {
  const client = useQueryClient()
  const [params, setParams] = useSearchParams()
  const branch = useChoices(session, userId, { kind: 'branches' }, params.get('branch'))
  const branchId = branch.value?.id
  const semester = useChoices(
    session,
    userId,
    branchId ? { kind: 'semesters', branch_id: branchId } : null,
    params.get('semester'),
  )
  const term = semester.value?.id
  const subjects = useChoices(
    session,
    userId,
    branchId && term ? { kind: 'subjects', branch_id: branchId, semester: term } : null,
    params.get('subject'),
  )
  const subjectId = subjects.value?.id
  const scope =
    branchId && term && subjectId
      ? { branch_id: branchId, semester: term, subject_id: subjectId }
      : null
  const versions = useChoices(
    session,
    userId,
    scope ? { kind: 'versions', ...scope } : null,
    params.get('version'),
  )
  const versionId = versions.value?.id
  const outline = useQuery({
    ...policy,
    queryKey: ['catalog', userId, 'outline', scope, versionId],
    enabled: !!versionId && !!scope,
    queryFn: ({ signal }) => {
      if (!versionId || !scope) throw new Error('Missing syllabus selection')
      return readOutline(session, scope, versionId, signal)
    },
  })
  const levels = [branch, semester, subjects, versions]
  const error = levels.find((level) => level.error)?.error ?? outline.error
  const status = error instanceof ApiError ? error.status : undefined

  function choose(field: 'branch' | 'semester' | 'subject' | 'version', id: string) {
    const next = new URLSearchParams()
    for (const [name, item] of [
      ['branch', branch],
      ['semester', semester],
      ['subject', subjects],
      ['version', versions],
    ] as const) {
      if (name === field) {
        if (id) next.set(name, id)
        break
      }
      if (item.value) next.set(name, item.value.id)
    }
    setParams(next)
  }
  function reload(reset = false) {
    if (reset) setParams({})
    void client.invalidateQueries({ queryKey: ['catalog', userId] })
  }
  return {
    branch,
    semester,
    subjects,
    versions,
    choose,
    reload,
    error,
    status,
    stale: status === 404 || levels.some((level) => level.stale),
    empty: levels.some((level) => level.empty),
    loading: levels.some((level) => level.loading) || (!!versionId && outline.isPending),
    outline: outline.isSuccess ? outline.data : undefined,
  }
}
