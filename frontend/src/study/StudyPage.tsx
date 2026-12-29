import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, BookOpen, Camera, Files } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import { ApiError, type Session } from '../auth/session'
import { readOutline } from '../catalog/api'
import { catalogText } from '../catalog/strings'
import { isId } from '../chat/api'
import type { Language } from '../content'
import { Button, Skeleton } from '../ui'
import { Explorer } from './Explorer'
import { Photo } from './Photo'
import { studyText } from './strings'
import './study.css'

type Props = { session: Session; userId: string; language: Language; mode: 'photo' | 'pyq' }
export default function StudyPage({ session, userId, language, mode }: Props) {
  const t = studyText[language]
  const labels = catalogText[language]
  const [params] = useSearchParams()
  const version = params.get('version')
  const course = useQuery({
    queryKey: ['study', userId, version],
    enabled: isId(version),
    gcTime: 0,
    retry: false,
    networkMode: 'always',
    queryFn: ({ signal }) => readOutline(session, null, version ?? '', signal),
  })
  const outline = course.isSuccess ? course.data : undefined
  const target = outline
    ? `/dashboard?branch=${outline.branchId}&semester=${outline.semester}&subject=${outline.subjectId}&version=${outline.id}`
    : '/dashboard'
  const Icon = mode === 'pyq' ? Files : Camera
  const other = mode === 'pyq' ? 'photo' : 'pyq'
  const OtherIcon = mode === 'pyq' ? Camera : Files
  const denied = course.error instanceof ApiError && [403, 404].includes(course.error.status)
  return (
    <main id="main" className="study-page">
      <div className="wrap">
        <Link className="study-back" to={target}>
          <ArrowLeft size={16} />
          {t.dashboard}
        </Link>
        <div className="study-heading">
          <div className="study-symbol">
            <Icon size={26} />
          </div>
          <div className="study-title">
            <h1>{labels[mode]}</h1>
            {outline && (
              <p>
                {outline.code} · {outline.subject} · {outline.scheme}
              </p>
            )}
          </div>
          {outline && (
            <Link className="button secondary" to={`/${other}?version=${outline.id}`}>
              <OtherIcon size={17} />
              {labels[other]}
            </Link>
          )}
        </div>
        {!isId(version) || denied ? (
          <div className="study-box study-state">
            <BookOpen size={32} />
            <h2>{t.choose}</h2>
            <p>{t.scope}</p>
            <Link className="button primary" to="/dashboard">
              {t.dashboard}
            </Link>
          </div>
        ) : course.isError ? (
          <div className="study-box study-state">
            <p role="alert">{t.failed}</p>
            <Button onClick={() => void course.refetch()}>{t.refresh}</Button>
          </div>
        ) : outline ? (
          mode === 'pyq' ? (
            <Explorer key={outline.id} session={session} userId={userId} outline={outline} t={t} />
          ) : (
            <Photo key={outline.id} session={session} outline={outline} language={language} />
          )
        ) : (
          <Skeleton label={t.working} />
        )}
      </div>
    </main>
  )
}
