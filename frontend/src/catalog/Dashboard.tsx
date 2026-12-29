import {
  BookMarked,
  BookOpen,
  Camera,
  Check,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  ExternalLink,
  FileCheck2,
  Files,
  GraduationCap,
  LibraryBig,
  type LucideIcon,
  MessageCircle,
  PanelLeft,
  RefreshCw,
} from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { Link } from 'react-router'
import type { Account } from '../auth/api'
import type { Session } from '../auth/session'
import type { Language } from '../content'
import { Button, SearchField, Skeleton } from '../ui'
import { matchingUnits, type Outline, type Unit } from './api'
import { officialReferences } from './officialReferences'
import { catalogText, type Labels } from './strings'
import { useCatalog } from './useCatalog'
import './dashboard.css'

type Catalog = ReturnType<typeof useCatalog>

function Selector({
  label,
  choices,
  placeholder,
  select,
}: {
  label: string
  choices: Catalog['branch']
  placeholder: string
  select: (id: string) => void
}) {
  return (
    <label className="course-field">
      <span>{label}</span>
      <span className="course-select">
        <select
          aria-label={label}
          disabled={!choices.items?.length}
          value={choices.value?.id ?? ''}
          onChange={(event) => select(event.target.value)}
        >
          <option disabled value="">
            {placeholder}
          </option>
          {choices.items?.map((item) => (
            <option key={item.id} value={item.id}>
              {item.code ? `${item.code} · ${item.label}` : item.label}
            </option>
          ))}
        </select>
        <ChevronDown size={17} aria-hidden="true" />
      </span>
    </label>
  )
}

function Courses({ catalog: c, t }: { catalog: Catalog; t: Labels }) {
  return (
    <aside className="course-panel" aria-label={t.courses}>
      <h2>
        <GraduationCap aria-hidden="true" size={23} />
        {t.courses}
      </h2>
      <div className="course-fields">
        <Selector
          label={t.branch}
          choices={c.branch}
          placeholder={t.choose}
          select={(id) => c.choose('branch', id)}
        />
        <Selector
          label={t.semester}
          choices={c.semester}
          placeholder={t.choose}
          select={(id) => c.choose('semester', id)}
        />
      </div>
      <div className="course-subjects">
        <h3>
          {t.subjects}
          {c.subjects.items && <span>{c.subjects.items.length}</span>}
        </h3>
        {c.subjects.items?.map((subject) => {
          const active = c.subjects.value?.id === subject.id
          return (
            <button
              key={subject.id}
              type="button"
              aria-pressed={active}
              onClick={() => {
                if (!active) c.choose('subject', subject.id)
              }}
            >
              <span>
                <small>{subject.code}</small>
                {subject.label}
              </span>
              {active ? (
                <Check size={18} aria-hidden="true" />
              ) : (
                <ChevronRight size={18} aria-hidden="true" />
              )}
            </button>
          )
        })}
        {c.subjects.loading ? (
          <Skeleton label={t.loading} />
        ) : (
          !c.subjects.items?.length && (
            <p>
              {c.branch.empty || c.semester.empty || c.subjects.empty
                ? t.noSubjects
                : t.chooseScope}
            </p>
          )
        )}
      </div>
    </aside>
  )
}

function Message({
  icon: Icon,
  title,
  body,
  children,
}: {
  icon: LucideIcon
  title: string
  body: string
  children?: ReactNode
}) {
  return (
    <div className="course-message">
      <div className="message-icon">
        <Icon size={32} aria-hidden="true" />
      </div>
      <div role="status">
        <h2>{title}</h2>
        <p>{body}</p>
      </div>
      {children}
    </div>
  )
}

function UnitList({ t, units, searching }: { t: Labels; units: Unit[]; searching: boolean }) {
  const [open, setOpen] = useState(
    () => new Set(units.filter((_, i) => searching || i === 0).map((unit) => unit.id)),
  )
  const allOpen = units.every((unit) => open.has(unit.id))
  return (
    <>
      <div className="unit-toolbar">
        <h3>
          {t.units} <span>{units.length}</span>
        </h3>
        <button
          type="button"
          onClick={() => setOpen(new Set(allOpen ? [] : units.map((unit) => unit.id)))}
        >
          {allOpen ? t.collapse : t.all}
        </button>
      </div>
      {units.map((unit) => {
        const expanded = open.has(unit.id)
        return (
          <div key={unit.id} className="unit-block">
            <button
              type="button"
              aria-expanded={expanded}
              aria-controls={`unit-${unit.id}`}
              onClick={() => {
                const next = new Set(open)
                if (expanded) next.delete(unit.id)
                else next.add(unit.id)
                setOpen(next)
              }}
            >
              <span className="unit-number">
                {t.unit} {unit.number}
              </span>
              <span>{unit.title}</span>
              <ChevronDown size={19} aria-hidden="true" />
            </button>
            <div hidden={!expanded} id={`unit-${unit.id}`}>
              {unit.topics.length ? (
                <ol aria-label={t.topics}>
                  {unit.topics.map((topic) => (
                    <li key={topic.id} value={topic.position}>
                      {topic.title}
                    </li>
                  ))}
                </ol>
              ) : (
                <p>{t.noTopics}</p>
              )}
            </div>
          </div>
        )
      })}
    </>
  )
}

function Syllabus({ outline, t }: { outline: Outline; t: Labels }) {
  const [search, setSearch] = useState('')
  const units = matchingUnits(outline.units, search)
  return (
    <>
      <div className="course-source">
        <FileCheck2 aria-hidden="true" size={18} />
        <p>
          <strong>{t.source}</strong> · {outline.source.title} · {t.revision}{' '}
          {outline.source.revision}
          {outline.effective && (
            <>
              {' '}
              · {t.effective} <time dateTime={outline.effective}>{outline.effective}</time>
            </>
          )}
        </p>
      </div>
      <div className="study-actions flex flex-wrap gap-3">
        <Link className="button primary" to={`/chat?version=${outline.id}`}>
          <MessageCircle size={18} />
          {t.tutor}
        </Link>
        <Link className="button secondary" to={`/pyq?version=${outline.id}`}>
          <Files size={18} />
          {t.pyq}
        </Link>
        <Link className="button secondary" to={`/photo?version=${outline.id}`}>
          <Camera size={18} />
          {t.photo}
        </Link>
      </div>
      {outline.units.length ? (
        <>
          <SearchField label={t.search} value={search} onChange={setSearch} />
          {units.length ? (
            <UnitList key={search.trim()} units={units} searching={!!search.trim()} t={t} />
          ) : (
            <div className="course-no-results">
              <p role="status">{t.noMatch}</p>
              <Button tone="secondary" onClick={() => setSearch('')}>
                {t.clear}
              </Button>
            </div>
          )}
        </>
      ) : (
        <p role="status">{t.noUnits}</p>
      )}
    </>
  )
}

function OfficialReferences({ t }: { t: Labels }) {
  return (
    <section className="catalog-references" aria-labelledby="catalog-references-heading">
      <h3 id="catalog-references-heading">{t.officialReferences}</h3>
      <p>{t.officialReferencesHint}</p>
      <ul>
        {officialReferences.map(({ href, label }) => (
          <li key={href}>
            <a href={href} target="_blank" rel="noopener noreferrer">
              {t[label]}
              <ExternalLink size={15} aria-hidden="true" />
            </a>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Reader({ t, catalog: c }: { t: Labels; catalog: Catalog }) {
  if (c.stale)
    return (
      <Message icon={BookMarked} title={t.unavailable} body={t.changed}>
        <Button onClick={() => c.reload(true)}>{t.reset}</Button>
      </Message>
    )
  if (c.error)
    return (
      <Message
        icon={CircleAlert}
        title={t.error}
        body={c.status === 429 ? t.limit : c.status === 403 ? t.denied : t.offline}
      >
        <Button tone="secondary" onClick={() => c.reload()}>
          <RefreshCw size={16} />
          {t.retry}
        </Button>
      </Message>
    )
  if (c.empty)
    return (
      <Message icon={LibraryBig} title={c.branch.empty ? t.empty : t.none} body={t.wait}>
        <Button tone="secondary" onClick={() => c.reload()}>
          <RefreshCw size={16} />
          {t.check}
        </Button>
        {c.branch.empty && <OfficialReferences t={t} />}
      </Message>
    )
  const subject = c.subjects.value
  if (!subject)
    return c.loading ? (
      <Skeleton label={t.loading} />
    ) : (
      <Message
        icon={PanelLeft}
        title={c.semester.value ? t.chooseSubject : t.courses}
        body={c.semester.value ? t.chooseSubjectHint : t.chooseScope}
      />
    )
  return (
    <>
      <div className="reader-title">
        <div>
          <span className="course-code">
            <BookOpen size={17} aria-hidden="true" />
            {subject.code} · {t.syllabus}
          </span>
          <h2>{subject.label}</h2>
        </div>
        <Selector
          label={t.version}
          choices={c.versions}
          placeholder={t.choose}
          select={(id) => c.choose('version', id)}
        />
      </div>
      {c.loading ? (
        <Skeleton label={t.loading} />
      ) : c.outline ? (
        <Syllabus key={c.outline.id} t={t} outline={c.outline} />
      ) : (
        <p role="status">{t.chooseVersion}</p>
      )}
    </>
  )
}

export function Dashboard({
  session,
  user,
  language,
}: {
  session: Session
  user: Account
  language: Language
}) {
  const t = catalogText[language]
  const catalog = useCatalog(session, user.id)
  return (
    <main id="main" className="dashboard">
      <div className="wrap">
        <div className="dashboard-banner">
          <div>
            <span className="course-code">
              <BookMarked size={18} aria-hidden="true" />
              {t.dashboard}
            </span>
            <h1>{t.title}</h1>
            <p>{t.intro}</p>
          </div>
          <img src="/scholar.png" width="1402" height="1122" alt="" />
        </div>
        <div className="course-layout">
          <Courses t={t} catalog={catalog} />
          <section
            className="course-panel course-reader"
            aria-label={t.syllabus}
            aria-busy={catalog.loading}
          >
            <Reader t={t} catalog={catalog} />
          </section>
        </div>
      </div>
    </main>
  )
}
