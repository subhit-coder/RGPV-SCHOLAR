import { useQuery } from '@tanstack/react-query'
import { Activity, ArrowLeft, RotateCw } from 'lucide-react'
import { Link } from 'react-router'
import type { Copy } from './content'
import { apiOrigin } from './origin'
import { Button, Notice, Skeleton } from './ui'

export async function checkHealth(signal: AbortSignal) {
  const url = `${apiOrigin(import.meta.env.VITE_API_ORIGIN)}/health/live`
  const res = await fetch(url, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(5000)]),
    cache: 'no-store',
    credentials: 'omit',
    redirect: 'error',
  })
  if (res.status !== 200 || (await res.json())?.status !== 'ok') throw new Error('API unavailable')
  return true
}

export function ServiceStatus({ t }: { t: Copy }) {
  const { isFetching, isSuccess, refetch } = useQuery({
    queryKey: ['health', 'live'],
    queryFn: ({ signal }) => checkHealth(signal),
    retry: false,
    networkMode: 'always',
    refetchOnWindowFocus: false,
    gcTime: 0,
  })
  return (
    <main className="single" id="main">
      <div>
        <Activity className="accent mx-auto mb-4" size={36} aria-hidden="true" />
        <h1>{t.service}</h1>
        <p className="mt-3">{t.serviceNote}</p>
        {isFetching ? (
          <Skeleton label={t.checking} />
        ) : (
          <Notice title={isSuccess ? t.online : t.offline} tone={isSuccess ? 'success' : 'error'} />
        )}
        <div className="flex justify-center flex-wrap gap-3">
          <Link className="button secondary" to="/">
            <ArrowLeft size={18} />
            {t.returnHome}
          </Link>
          <Button disabled={isFetching} onClick={() => void refetch()}>
            <RotateCw size={17} />
            {t.retry}
          </Button>
        </div>
      </div>
    </main>
  )
}
