import { lazy, memo, Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { CommandPalette } from './components/CommandPalette'
import { Icon } from './components/Icon'
import { StatusBar } from './components/StatusBar'
import { NAV, NAV_GROUPS } from './navigation'
import { Academic } from './pages/Academic'
import { AgentCenter } from './pages/AgentCenter'
import { CommandCenter } from './pages/CommandCenter'
import { Components } from './pages/Components'
import { Knowledge } from './pages/Knowledge'
import { Projects } from './pages/Projects'
import { ProjectWorkspace } from './pages/ProjectWorkspace'
import { SafetyCenter } from './pages/SafetyCenter'
import { Settings } from './pages/Settings'
import { Talk } from './pages/Talk'
import { Testing } from './pages/Testing'
import { Workspace } from './pages/Workspace'
import { Loading, Notifications } from './ui'
import { useWork, WorkProvider } from './work'

const Electronics = lazy(() => import('./pages/Electronics').then((m) => ({ default: m.Electronics }))
  .catch(() => ({ default: () => <p className="text-warn">This page did not load. Reload it to try again.</p> }))) // only who opens it loads it
const pageLoadFailed = () => ({ default: () => <p className="text-warn">This page did not load. Reload it to try again.</p> })
const CodeLab = lazy(() => import('./pages/CodeLab').then((m) => ({ default: m.CodeLab })).catch(pageLoadFailed))
const Microfactory = lazy(() => import('./pages/Microfactory').then((m) => ({ default: m.Microfactory })).catch(pageLoadFailed))

const NARROW = 'dagsmith-narrow'

/** `#/projects/<id>/<tab>` -> ['projects', id, tab]. */
function useRoute() {
  const read = () => location.hash.replace(/^#\/?/, '').split('/').map((part) => { try { return decodeURIComponent(part) } catch { return part } })
  const [route, set] = useState(read)
  useEffect(() => {
    const update = () => set(read())
    addEventListener('hashchange', update)
    return () => removeEventListener('hashchange', update)
  }, [])
  return route
}

/** Memo: a poll must not draw a page again that does not use the shared work. */
const Content = memo(({ route: [page, id, part] }: { route: string[] }) => {
  switch (page) {
    case 'projects': return id ? <ProjectWorkspace key={id} id={id} tab={part} /> : <Projects />
    case 'talk': // the old address
    case 'assistant': return <Talk projectId={id} />
    case 'agents': return <AgentCenter />
    case 'workspace': return <Workspace project={id} result={part} />
    case 'electronics': return <Suspense fallback={<Loading what="Loading Electronics" lines={6} />}><Electronics tab={id} item={part} /></Suspense>
    case 'code': return <Suspense fallback={<Loading what="Loading Code Lab" />}><CodeLab id={id} /></Suspense>
    case 'microfactory': return <Suspense fallback={<Loading what="Loading Microfactory" />}><Microfactory tab={id} item={part} /></Suspense>
    case 'components': return <Components tab={id} item={part} />
    case 'testing': return <Testing />
    case 'knowledge': return <Knowledge />
    case 'academic': return <Academic id={id} />
    case 'safety': return <SafetyCenter />
    case 'settings': return <Settings />
    default: return <CommandCenter />
  }
})

function Shell() {
  const route = useRoute()
  const page = route[0] === 'talk' ? 'assistant' : route[0]
  const [narrow, setNarrow] = useState(() => localStorage.getItem(NARROW) === '1')
  const [open, setOpen] = useState(false) // the menu on a small screen
  const [palette, setPalette] = useState(false)
  const { projects, hardware } = useWork()
  const first = useRef(true)
  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPalette((v) => !v) }
      if (e.key === 'Escape' && open) setOpen(false)
    }
    addEventListener('keydown', keys)
    return () => removeEventListener('keydown', keys)
  }, [open])
  useLayoutEffect(() => { document.documentElement.dataset.page = page || 'command' }, [page])
  useEffect(() => {
    setOpen(false)
    const main = document.getElementById('main')!
    main.scrollTop = 0 // a new address starts at its top
    document.title = `${NAV.find(([path]) => path === page)?.[1] ?? NAV[0][1]} - Dagsmith`
    if (first.current) { first.current = false; return }
    // When the link that was pressed is gone, the keyboard goes on from the new page and not from the top.
    const frame = requestAnimationFrame(() => {
      const at = document.activeElement
      if (!at || at === document.body || at.checkVisibility?.() === false) main.focus({ preventScroll: true })
    })
    return () => cancelAnimationFrame(frame)
  }, [route])
  const fold = () => { localStorage.setItem(NARROW, narrow ? '0' : '1'); setNarrow(!narrow) }
  const waiting: Record<string, number> = { projects: projects?.filter((p) => p.results.some((r) => r.needs_decision)).length ?? 0, safety: hardware.length }

  return (
    <div className="flex h-dvh flex-col lg:flex-row">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-raised focus:p-3" onClick={(e) => { e.preventDefault(); document.getElementById('main')?.focus() }}>Skip to the content</a>
      <aside className={`flex max-h-[45dvh] shrink-0 flex-col border-line bg-side/95 transition-[width] max-lg:border-b lg:max-h-none lg:border-r ${narrow ? 'lg:w-16' : 'lg:w-56'}`}>
        <div className="flex h-12 items-center justify-between gap-2 px-4">
          <a href="#/" className="flex items-center gap-2.5 font-display text-xl font-semibold tracking-wide" aria-label="Dagsmith, to the command center">
            <svg aria-hidden viewBox="0 0 24 24" className="size-6 shrink-0 text-accent" fill="none" stroke="currentColor" strokeWidth="1.75"><path d="M12 2l8.700 5v10L12 22l-8.700-5V7z" /><path d="M8.500 7.500H11a4.500 4.500 0 0 1 0 9H8.500z" /></svg>
            <span className={narrow ? 'lg:hidden' : ''}>Dagsmith</span>
          </a>
          <button type="button" className="btn-quiet lg:hidden" aria-expanded={open} aria-controls="nav" onClick={() => setOpen(!open)}><Icon name={open ? 'close' : 'menu'} />Menu</button>
        </div>
        <nav id="nav" aria-label="Main navigation" className={`min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain p-2 ${open ? 'max-lg:block' : 'max-lg:hidden'} lg:block`}>
          {NAV_GROUPS.map((group) => (
            <div key={group} role="group" aria-labelledby={`nav-group-${group.toLowerCase()}`}>
              <p id={`nav-group-${group.toLowerCase()}`} className={`label mb-1 px-3 text-[0.65rem] tracking-widest uppercase ${narrow ? 'lg:sr-only' : ''}`}>{group}</p>
              <div className="flex flex-col gap-0.5 max-lg:grid max-lg:grid-cols-2 max-sm:grid-cols-1">
                {NAV.filter(([, , , itemGroup]) => itemGroup === group).map(([path, label, icon]) => (
                  <a key={path} href={`#/${path}`} aria-current={page === path ? 'page' : undefined} title={narrow ? label : undefined}
                    className="relative flex items-center gap-3 rounded-md px-3 py-2 text-dim transition-colors hover:bg-raised/60 hover:text-text aria-[current]:bg-linear-to-r aria-[current]:from-accent/20 aria-[current]:to-transparent aria-[current]:font-medium aria-[current]:text-text aria-[current]:shadow-[inset_2px_0_0_var(--color-accent)]">
                    <span className="shrink-0" style={{ color: `var(--hue-${path || 'command'})` }}><Icon name={icon} className="size-[18px]" /></span>
                    <span className={`truncate ${narrow ? 'lg:sr-only' : ''}`}>{label}</span>
                    {waiting[path] > 0 && <span className={`rounded-full bg-warn px-1.5 text-xs font-semibold text-ink ${narrow ? 'lg:absolute lg:top-0.5 lg:right-0.5' : 'ml-auto'}`}>{waiting[path]}<span className="sr-only"> waiting for you</span></span>}
                  </a>
                ))}
              </div>
            </div>
          ))}
        </nav>
        <button type="button" className="btn-quiet m-2 max-lg:hidden" aria-label={narrow ? 'Widen the menu' : 'Narrow the menu'} onClick={fold}><Icon name={narrow ? 'right' : 'left'} /></button>
      </aside>
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex min-h-12 shrink-0 items-center gap-3 border-b border-line bg-side/85 px-4 py-2 lg:px-6">
          <StatusBar />
          <button type="button" className="btn shrink-0 gap-2 border-line bg-panel/80 px-2.5 text-xs text-dim hover:text-text" aria-label="Open command palette" aria-keyshortcuts="Control+K Meta+K" title="Jump to a page, project or task (Ctrl+K)" onClick={() => setPalette(true)}>
            <Icon name="search" className="size-3.5" />
            <span className="max-md:sr-only">Jump to…</span>
            <kbd className="hidden rounded border border-line bg-ink px-1.5 font-mono text-[0.65rem] text-dim sm:inline">Ctrl K</kbd>
          </button>
        </header>
        <main id="main" tabIndex={-1} className="relative min-h-0 flex-1 overflow-y-auto p-4 outline-none lg:p-6"><div className="mx-auto max-w-[110rem]"><Content route={route} /></div></main>
      </div>
      {palette && <CommandPalette open onClose={() => setPalette(false)} projects={projects} />}
    </div>
  )
}

export const App = () => <Notifications><WorkProvider><Shell /></WorkProvider></Notifications>
