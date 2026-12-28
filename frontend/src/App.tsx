import { useEffect, useState } from 'react'
import { CommandCenter } from './pages/CommandCenter'
import { Knowledge } from './pages/Knowledge'
import { Agents } from './pages/Plan'
import { ProjectPage, Projects } from './pages/Projects'
import { SafetyCenter } from './pages/SafetyCenter'
import { Settings } from './pages/Settings'
import { Talk } from './pages/Talk'

const NAV = [
  ['', 'Command center'],
  ['projects', 'Projects'],
  ['talk', 'Talk'],
  ['knowledge', 'Knowledge'],
  ['safety', 'Safety center'],
  ['agents', 'Agents'],
  ['settings', 'Settings'],
] as const

function useRoute() {
  const read = () => location.hash.replace(/^#\/?/, '').split('/')
  const [route, set] = useState(read)
  useEffect(() => {
    const update = () => set(read())
    addEventListener('hashchange', update)
    return () => removeEventListener('hashchange', update)
  }, [])
  return route
}

export function App() {
  const [page, id] = useRoute()
  return (
    <div className="min-h-screen md:grid md:grid-cols-[13rem_minmax(0,1fr)]">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-line bg-panel p-4 md:block md:border-r md:border-b-0">
        <p className="text-lg font-bold tracking-wide text-accent">Dagsmith</p>
        <nav aria-label="Main" className="flex gap-1 md:mt-6 md:flex-col">
          {NAV.map(([path, label]) => (
            <a key={path} href={`#/${path}`} aria-current={page === path ? 'page' : undefined}
              className="rounded px-3 py-2 text-dim hover:text-text aria-[current]:bg-raised aria-[current]:font-semibold aria-[current]:text-text">
              {label}
            </a>
          ))}
        </nav>
      </header>
      <main className="mx-auto w-full max-w-6xl p-4 md:p-8">
        {page === 'projects' && id ? <ProjectPage key={id} id={id} /> : page === 'projects' ? <Projects /> : page === 'talk' ? <Talk /> : page === 'knowledge' ? <Knowledge /> : page === 'safety' ? <SafetyCenter /> : page === 'agents' ? <Agents /> : page === 'settings' ? <Settings /> : <CommandCenter />}
      </main>
    </div>
  )
}
