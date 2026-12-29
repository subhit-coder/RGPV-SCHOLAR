import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Camera,
  Check,
  ChevronRight,
  FileText,
  GraduationCap,
  MessageCircleMore,
  Play,
  Plus,
  ScanLine,
  Search,
  Sparkles,
} from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import type { Copy } from './content'
import { Button, Modal, Notice, SearchField } from './ui'

export type Panel = { kind: 'tour' | 'find' } | { kind: 'tool'; index: number }
type Props = { t: Copy; open: (panel: Panel) => void }

function Artwork() {
  return (
    <div className="artwork" aria-hidden="true">
      <div className="halo" />
      <svg
        aria-hidden="true"
        viewBox="0 0 600 475"
        className="doodles"
        fill="none"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M127 60C55 66 44 19 76 24S57 130 12 86" strokeWidth="2" strokeDasharray="5 7" />
        <g strokeWidth="2.7" transform="translate(112 26) rotate(7)">
          <path d="M0 25 57 0 40 53 23 35 15 45 15 31Z" fill="var(--paper)" />
          <path d="m15 31 42-31-34 35m-8 10 8-10" />
        </g>
        <g transform="translate(551 123) rotate(18)" strokeWidth="2.3">
          <ellipse rx="34" ry="12" />
          <ellipse rx="34" ry="12" transform="rotate(60)" />
          <ellipse rx="34" ry="12" transform="rotate(120)" />
          <circle r="4" fill="currentColor" />
        </g>
        <g strokeWidth="3.6">
          <path d="m74 326-15-1m20 14-21 9m29 2-11 15" />
          <path d="m472 48 8-12m2 22 18-8" />
        </g>
        <path d="M405 410c72 24 114-7 80-20s5 67 100 15" strokeWidth="2" strokeDasharray="5 8" />
        <circle cx="39" cy="278" r="5" strokeWidth="3" />
        <circle cx="525" cy="212" r="4" fill="currentColor" />
      </svg>
      <img src="/scholar.png" width="1402" height="1122" alt="" fetchPriority="high" />
    </div>
  )
}

function Hero({ t, open }: Props) {
  return (
    <section id="home" className="hero">
      <div className="wrap hero-grid">
        <div className="hero-copy">
          <div className="badge inline-flex items-center gap-2">
            <GraduationCap size={19} strokeWidth={2.1} />
            {t.badge}
          </div>
          <h1>
            {t.headline[0]}
            <br />
            {t.headline[1]}{' '}
            <span className="highlight">
              {t.headline[2]}
              <svg viewBox="0 0 210 17" fill="none" aria-hidden="true" preserveAspectRatio="none">
                <path
                  d="M3 12C43 1 141-3 206 9q5 1 2 3C147 6 68 7 7 16q-9 1-4-4Z"
                  fill="currentColor"
                />
              </svg>
            </span>
          </h1>
          <p>{t.intro}</p>
          <div className="actions flex items-center flex-wrap gap-4">
            <Link
              to="/#tools"
              className="button primary"
              onClick={() => {
                if (window.location.hash === '#tools')
                  document.getElementById('tools')?.scrollIntoView()
              }}
            >
              {t.explore}
              <ArrowRight size={20} />
            </Link>
            <Button tone="secondary" onClick={() => open({ kind: 'tour' })}>
              <span className="play">
                <Play size={11} fill="currentColor" />
              </span>
              {t.how}
            </Button>
          </div>
        </div>
        <Artwork />
      </div>
    </section>
  )
}

const icons = [MessageCircleMore, FileText, Camera, BookOpen]
function ToolIcon({ index }: { index: number }) {
  const Icon = icons[index] ?? Sparkles
  return (
    <span className="tool-icon" data-tool={index} aria-hidden="true">
      <Icon size={28} strokeWidth={1.9} />
      {index === 0 && <Sparkles size={16} strokeWidth={2.2} />}
    </span>
  )
}

function Tools({ t, open }: Props) {
  return (
    <section className="tools wrap" id="tools">
      <h2 className="section-heading">
        <span>{t.toolsTitle}</span>
      </h2>
      <div className="tool-grid grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4">
        {t.tools.map(({ name, description }, index) => (
          <button
            type="button"
            key={name}
            className="tool text-left"
            data-tool={index}
            onClick={() => open({ kind: 'tool', index })}
          >
            <span className="flex items-start justify-between">
              <ToolIcon index={index} />
              <ArrowUpRight className="corner" size={21} aria-hidden="true" />
            </span>
            <strong>{name}</strong>
            <span className="tool-description">{description}</span>
          </button>
        ))}
      </div>
      <Button className="tool-search" tone="secondary" onClick={() => open({ kind: 'find' })}>
        <Search size={17} />
        {t.goal}
      </Button>
    </section>
  )
}

function Faq({ t }: { t: Copy }) {
  return (
    <section className="faq wrap" id="faq">
      <h2 className="section-heading">{t.faq}</h2>
      {t.questions.map(([q, a]) => (
        <details key={q}>
          <summary className="flex cursor-pointer justify-between items-center gap-5">
            {q}
            <Plus className="shrink-0" size={21} aria-hidden="true" />
          </summary>
          <p>{a}</p>
        </details>
      ))}
    </section>
  )
}

export function Landing({ t, open }: Props) {
  return (
    <main id="main">
      <Hero t={t} open={open} />
      <Tools t={t} open={open} />
      <Faq t={t} />
    </main>
  )
}

function Tour({ t, finish }: { t: Copy; finish: () => void }) {
  const [step, setStep] = useState(0)
  const SlideIcon = [GraduationCap, ScanLine, BookOpen][step] ?? Sparkles
  const last = step === t.tour.length - 1
  return (
    <>
      <div className="tour" aria-live="polite" aria-atomic="true">
        <div className="flex justify-between items-center accent font-semibold">
          <SlideIcon size={34} aria-hidden="true" />
          <span>
            {step + 1} / {t.tour.length}
          </span>
        </div>
        <h3>{t.tour[step]?.[0]}</h3>
        <p>{t.tour[step]?.[1]}</p>
      </div>
      <div className="flex justify-between gap-2">
        <Button disabled={step === 0} tone="secondary" onClick={() => setStep(step - 1)}>
          <ArrowLeft size={16} />
          {t.back}
        </Button>
        <Button onClick={() => (last ? finish() : setStep(step + 1))}>
          {last ? t.explore : t.next}
          <ArrowRight size={16} />
        </Button>
      </div>
    </>
  )
}

export function StudyDialog({ t, initial, close }: { t: Copy; initial: Panel; close: () => void }) {
  const [panel, setPanel] = useState(initial)
  const [search, setSearch] = useState('')
  const tool = panel.kind === 'tool' ? t.tools[panel.index] : undefined
  const results = t.tools
    .map((item, index) => ({ ...item, index }))
    .filter((item) =>
      [item.name, item.description, item.keywords]
        .join(' ')
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
    )
  const find = () => setPanel({ kind: 'find' })
  return (
    <Modal
      title={tool?.name ?? (panel.kind === 'tour' ? t.how : t.goal)}
      closeLabel={t.close}
      onDismiss={close}
    >
      {panel.kind === 'tour' && <Tour t={t} finish={find} />}
      {panel.kind === 'find' && (
        <>
          <SearchField label={t.search} value={search} onChange={setSearch} />
          {results.length === 0 ? (
            <Notice title={t.noResults}>
              <Button tone="secondary" className="mt-4" onClick={() => setSearch('')}>
                {t.clear}
              </Button>
            </Notice>
          ) : (
            <div className="results">
              {results.map((item) => (
                <button
                  type="button"
                  className="flex items-center gap-3 w-full"
                  key={item.name}
                  onClick={() => setPanel({ kind: 'tool', index: item.index })}
                >
                  <ToolIcon index={item.index} />
                  {item.name}
                  <ChevronRight size={18} className="ml-auto" />
                </button>
              ))}
            </div>
          )}
        </>
      )}
      {panel.kind === 'tool' && tool && (
        <div className="guide">
          <ToolIcon index={panel.index} />
          <p>{tool.guide}</p>
          <div className="flex flex-wrap gap-3">
            <Button tone="secondary" onClick={find}>
              <ArrowLeft size={16} />
              {t.features}
            </Button>
            {tool.dashboardAction && (
              <Link className="button primary" to="/dashboard" onClick={close}>
                {tool.dashboardAction}
                <ArrowRight size={16} />
              </Link>
            )}
          </div>
        </div>
      )}
      <p className="preview flex gap-2">
        <Check className="shrink-0" size={16} />
        {t.preview}
      </p>
    </Modal>
  )
}
