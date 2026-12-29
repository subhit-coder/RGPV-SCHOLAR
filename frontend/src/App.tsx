import { ArrowLeft, ArrowRight, ChevronDown, Globe2, Menu, Moon, Sun, X } from 'lucide-react'
import { lazy, Suspense, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { Link, Navigate, Route, Routes, useLocation } from 'react-router'
import { adminText } from './admin/strings'
import { AuthScreen } from './auth/AuthScreen'
import { Session } from './auth/session'
import { authText, screenFor } from './auth/strings'
import { Dashboard } from './catalog/Dashboard'
import { catalogText } from './catalog/strings'
import { type Copy, copy, type Language } from './content'
import { Landing, type Panel, StudyDialog } from './Landing'
import { ServiceStatus } from './status'
import { Button, Skeleton } from './ui'

const ChatPage = lazy(() => import('./chat/ChatPage'))
const StudyPage = lazy(() => import('./study/StudyPage'))
const AdminPage = lazy(() => import('./admin/AdminPage'))
const StaffPage = lazy(() => import('./staff/StaffPage'))
const protectedPages = ['dashboard', 'chat', 'pyq', 'photo', 'admin', 'staff'] as const

function Brand() {
  return (
    <Link className="brand inline-flex items-center" to="/#home" lang="en">
      <img src="/mark.svg" alt="" width="42" height="40" />
      <span>
        RGPV Scholar <b>AI</b>
      </span>
    </Link>
  )
}

function readLanguage(): Language {
  try {
    return localStorage.getItem('scholar-language') === 'hi' ? 'hi' : 'en'
  } catch {
    return 'en'
  }
}

function save(key: string, value: string) {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* Preferences still work for this visit. */
  }
}

function Header({
  t,
  signedIn,
  language,
  setLanguage,
  open,
}: {
  t: Copy
  signedIn: boolean
  language: Language
  setLanguage: (lang: Language) => void
  open: (panel: Panel) => void
}) {
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === 'dark')
  const [expanded, setExpanded] = useState(false)
  const menu = useRef<HTMLButtonElement>(null)
  const bar = useRef<HTMLElement>(null)
  const { pathname, hash } = useLocation()
  const a = authText[language]
  const destination = signedIn ? '/account' : '/login'
  const profile = signedIn ? a.account : a.login
  const [section, setSection] = useState('home')
  useEffect(() => {
    if (pathname !== '/') return
    const sync = () => {
      const active = ['faq', 'tools'].find(
        (id) =>
          (document.getElementById(id)?.getBoundingClientRect().top ?? Infinity) <
          window.innerHeight * 0.48,
      )
      setSection(active ?? 'home')
    }
    sync()
    window.addEventListener('scroll', sync, { passive: true })
    return () => window.removeEventListener('scroll', sync)
  }, [pathname])

  useEffect(() => {
    setExpanded(false)
    if (pathname === '/' && hash) document.getElementById(hash.slice(1))?.scrollIntoView()
    else window.scrollTo({ top: 0, behavior: 'instant' })
  }, [hash, pathname])

  useEffect(() => {
    if (!expanded) return
    bar.current?.querySelector<HTMLElement>('nav a')?.focus()
    function outside(e: Event) {
      if (!bar.current?.contains(e.target as Node)) setExpanded(false)
    }
    function dismissOnEscape(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        setExpanded(false)
        menu.current?.focus()
      }
    }
    document.addEventListener('keydown', dismissOnEscape)
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', outside)
    return () => {
      document.removeEventListener('keydown', dismissOnEscape)
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('focusin', outside)
    }
  }, [expanded])

  function show(panel: Panel) {
    if (expanded) {
      setExpanded(false)
      menu.current?.focus()
    }
    open(panel)
  }
  function nav(id: string, label: string) {
    return (
      <Link
        to={`/#${id}`}
        aria-current={pathname === '/' && section === id ? 'location' : undefined}
        onClick={() => {
          setExpanded(false)
          if (pathname === '/' && hash === `#${id}`) document.getElementById(id)?.scrollIntoView()
        }}
      >
        {label}
      </Link>
    )
  }
  const theme = dark ? t.light : t.dark
  return (
    <header className="site-header" ref={bar}>
      <div className="wrap header-row flex items-center justify-between">
        <Brand />
        <nav id="primary-nav" aria-label={t.menu} data-expanded={expanded}>
          {nav('home', t.home)}
          {nav('tools', t.features)}
          {signedIn ? (
            <Link
              to="/dashboard"
              aria-current={pathname === '/dashboard' ? 'page' : undefined}
              onClick={() => setExpanded(false)}
            >
              {a.dashboard}
            </Link>
          ) : (
            <button type="button" onClick={() => show({ kind: 'tour' })}>
              {t.how}
            </button>
          )}
          {signedIn ? (
            <Link
              to="/chat"
              aria-current={pathname === '/chat' ? 'page' : undefined}
              onClick={() => setExpanded(false)}
            >
              {a.chat}
            </Link>
          ) : (
            nav('faq', t.faq)
          )}
          <Link onClick={() => setExpanded(false)} className="menu-auth" to={destination}>
            {profile}
          </Link>
          {!signedIn && (
            <Link onClick={() => setExpanded(false)} className="mobile-find" to="/register">
              {a.register}
            </Link>
          )}
        </nav>
        <div className="flex items-center controls">
          <label
            className="lang relative inline-flex items-center justify-center"
            title={t.language}
          >
            <Globe2 size={18} />
            <span aria-hidden="true">{language === 'en' ? 'EN' : 'हिं'}</span>
            <ChevronDown size={14} />
            <select
              className="absolute inset-0 w-full cursor-pointer opacity-0"
              aria-label={t.language}
              value={language}
              onChange={(e) => setLanguage(e.target.value === 'hi' ? 'hi' : 'en')}
            >
              <option value="en" lang="en">
                English
              </option>
              <option value="hi" lang="hi">
                हिन्दी
              </option>
            </select>
          </label>
          <Button
            tone="icon"
            className="theme"
            aria-label={theme}
            title={theme}
            onClick={() => {
              const value = dark ? 'light' : 'dark'
              document.documentElement.dataset.theme = value
              save('scholar-theme', value)
              setDark(!dark)
            }}
          >
            {dark ? <Sun size={20} /> : <Moon size={20} />}
          </Button>
          {!signedIn && (
            <Link className="account-nav" to="/login">
              {a.login}
            </Link>
          )}
          <Link className="button primary get-started" to={signedIn ? destination : '/register'}>
            {signedIn ? profile : t.start}
            <ArrowRight size={17} />
          </Link>
          <button
            type="button"
            ref={menu}
            className="button icon menu"
            aria-controls="primary-nav"
            aria-label={t.menu}
            aria-expanded={expanded}
            onClick={() => setExpanded((v) => !v)}
          >
            {expanded ? <X /> : <Menu />}
          </button>
        </div>
      </div>
    </header>
  )
}

export function App() {
  const [language, setLanguage] = useState<Language>(readLanguage)
  const [panel, setPanel] = useState<Panel | null>(null)
  const t = copy[language]
  const location = useLocation()
  const screen = screenFor(location.pathname)
  const page = protectedPages.find(
    (name) => location.pathname.toLowerCase().replace(/\/$/, '') === `/${name}`,
  )
  const [session] = useState(() => new Session(screen === '/account' || !!page))
  const state = useSyncExternalStore(session.subscribe, session.read)
  useEffect(() => session.start(), [session])
  useEffect(() => {
    document.documentElement.lang = language
    const title = screen
      ? authText[language][screen]
      : page === 'staff'
        ? language === 'hi'
          ? 'शैक्षणिक समीक्षा'
          : 'Academic review'
        : page === 'admin'
          ? adminText[language].heading
          : page === 'pyq' || page === 'photo'
            ? catalogText[language][page]
            : page
              ? authText[language][page]
              : location.pathname === '/status'
                ? t.service
                : t.missing
    document.title =
      location.pathname === '/' ? `RGPV Scholar AI — ${t.badge}` : `${title} | RGPV Scholar AI`
  }, [language, t, screen, page, location.pathname])
  const waiting = (
    <main id="main" className="single">
      <Skeleton label={authText[language].checking} />
    </main>
  )
  return (
    <>
      <a href="#main" className="skip">
        {t.skip}
      </a>
      <Header
        signedIn={state.state !== 'guest'}
        t={t}
        language={language}
        setLanguage={(lang) => {
          save('scholar-language', lang)
          setLanguage(lang)
        }}
        open={setPanel}
      />
      {screen ? (
        <AuthScreen t={authText[language]} session={session} screen={screen} />
      ) : (
        <Routes>
          <Route path="/" element={<Landing t={t} open={setPanel} />} />
          <Route path="/status" element={<ServiceStatus t={t} />} />
          {protectedPages.map((name) => (
            <Route
              key={name}
              path={`/${name}`}
              element={
                state.state === 'active' ? (
                  <Suspense fallback={waiting}>
                    {name === 'dashboard' ? (
                      <Dashboard
                        key={state.user.id}
                        user={state.user}
                        session={session}
                        language={language}
                      />
                    ) : name === 'admin' ? (
                      <AdminPage
                        key={state.user.id}
                        user={state.user}
                        session={session}
                        language={language}
                      />
                    ) : name === 'staff' ? (
                      <StaffPage
                        key={state.user.id}
                        user={state.user}
                        session={session}
                        language={language}
                      />
                    ) : name === 'chat' ? (
                      <ChatPage
                        key={state.user.id}
                        userId={state.user.id}
                        session={session}
                        language={language}
                      />
                    ) : (
                      <StudyPage
                        key={state.user.id}
                        mode={name}
                        userId={state.user.id}
                        session={session}
                        language={language}
                      />
                    )}
                  </Suspense>
                ) : state.state === 'checking' ? (
                  waiting
                ) : (
                  <Navigate replace to={state.state === 'error' ? '/account' : '/login'} />
                )
              }
            />
          ))}
          <Route
            path="*"
            element={
              <main className="single" id="main">
                <div>
                  <p className="accent font-bold mb-3">404</p>
                  <h1>{t.missing}</h1>
                  <Link className="button primary mt-6" to="/">
                    <ArrowLeft size={18} />
                    {t.returnHome}
                  </Link>
                </div>
              </main>
            }
          />
        </Routes>
      )}
      <footer>
        <div className="wrap flex flex-wrap items-center justify-between gap-5">
          <Brand />
          <p>{t.independent}</p>
          <Link to="/status">{t.service}</Link>
        </div>
      </footer>
      {panel && <StudyDialog t={t} initial={panel} close={() => setPanel(null)} />}
    </>
  )
}
