import type { ReactNode } from 'react'
import { useLoad, type Agent } from '../api'
import { ago, Badge, Empty, Loading, Problem, StatusText, TaskBadge, typeName, words } from '../ui'
import { useWork } from '../work'

const Part = ({ title, children }: { title: string; children: ReactNode }) => <div><h3 className="label mb-1">{title}</h3>{children}</div>

/** What Dagsmith knows about the chosen project now. It only shows and links: decisions are made in the project page. */
export function ProjectFacts({ id }: { id: string }) {
  const { projects, hardware, error, reload } = useWork()
  const agents = useLoad<Agent[]>('/agents')
  if (!id) return <Empty>Choose a project to see its status, its work and its newest results here.</Empty>
  if (!projects) return error ? <Problem retry={() => void reload()}>{error}</Problem> : <Loading what="Loading the project" />
  const p = projects.find((x) => x.id === id)
  if (!p) return <Empty>This project is not active, so it has no live facts. <a className="link" href={`#/projects/${id}`}>Open the project</a></Empty>

  const open = p.tasks.filter((t) => t.status === 'running' || t.status === 'failed')
  const decide = p.results.filter((r) => r.needs_decision)
  const physical = hardware.filter((h) => h.project_id === id)
  return (
    <div className="space-y-4">
      {error && <Problem retry={() => void reload()}>These facts may be old. {error}</Problem>}
      <div><a className="link break-words font-medium" href={`#/projects/${id}`}>{p.name}</a><p><StatusText status={p.status} /></p></div>
      <Part title="Tasks">
        <p>{p.tasks.length ? `${p.tasks.filter((t) => t.status === 'succeeded').length} of ${p.tasks.length} tasks done` : 'No plan yet'}</p>
        <ul className="mt-1 space-y-2">{open.map((t) => <li key={t.id}><p className="break-words">{t.title}</p><p className="flex flex-wrap gap-x-3 text-xs"><TaskBadge status={t.status} /><span className="text-dim">{agents.data?.find((a) => a.id === t.agent)?.name ?? words(t.agent)}</span></p></li>)}</ul>
      </Part>
      <Part title="Waiting for your decision">
        {!decide.length && !physical.length && <p className="text-dim">Nothing</p>}
        <ul className="space-y-1">
          {decide.map((r) => <li key={r.id}><Badge tone="warn" open><a className="underline" href={`#/projects/${id}`}>{typeName(r.type)}, version {r.version}</a></Badge></li>)}
          {physical.map((h) => <li key={h.id}><Badge tone="warn" open><a className="underline" href="#/safety">{h.kind === 'upload' ? 'Upload to the board' : 'Read from the board'}</a></Badge></li>)}
        </ul>
      </Part>
      <Part title="Newest results">
        {!p.results.length && <p className="text-dim">None yet</p>}
        <ul className="space-y-2">{p.results.slice(0, 5).map((r) => (
          <li key={r.id}><a className="link" href={`#/workspace/${id}/${r.id}`}>{typeName(r.type)}, version {r.version}</a><p className="text-xs text-dim">{words(r.state)}, {ago(r.created_at)}</p></li>
        ))}</ul>
      </Part>
    </div>
  )
}
