import { useQuery } from '@tanstack/react-query'
import { Activity, ArrowLeft, RotateCw } from 'lucide-react'
import { Link } from 'react-router'
import type { Copy } from './content'
import { apiOrigin } from './origin'
import { Button, Notice, Skeleton } from './ui'

export async function checkHealth(signal: AbortSignal, check: 'live' | 'ready' = 'live') {
  const url = `${apiOrigin(import.meta.env.VITE_API_ORIGIN)}/health/${check}`
  const res = await fetch(url, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(5000)]),
    cache: 'no-store',
    credentials: 'omit',
    redirect: 'error',
  })
  const expected = check === 'live' ? 'ok' : 'ready'
  if (res.status !== 200 || (await res.json())?.status !== expected) {
    throw new Error('Health check unavailable')
  }
  return true
}

async function checkService(signal: AbortSignal) {
  const [live, ready] = await Promise.allSettled([
    checkHealth(signal),
    checkHealth(signal, 'ready'),
  ])
  return { live: live.status === 'fulfilled', ready: ready.status === 'fulfilled' }
}

export function ServiceStatus({ t }: { t: Copy }) {
  const { isFetching, data, refetch } = useQuery({
    queryKey: ['health', 'service'],
    queryFn: ({ signal }) => checkService(signal),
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
          <>
            <Notice
              title={data?.live ? t.online : t.offline}
              tone={data?.live ? 'success' : 'error'}
            />
            {data?.live && (
              <Notice
                title={data.ready ? t.dbReady : t.dbUnavailable}
                tone={data.ready ? 'success' : 'error'}
              />
            )}
          </>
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
