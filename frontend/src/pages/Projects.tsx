import { useState } from 'react'
import { call, STATUSES, useLoad, type LogEvent, type Project } from '../api'
import { Field, Panel, Problem, StatusText, useAction, when, words } from '../ui'
import { EventList } from './CommandCenter'
import { PlanSection } from './Plan'

export function Projects() {
  const [archived, setArchived] = useState(false)
  const { data, error } = useLoad<Project[]>(`/projects?archived=${archived}`)
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Projects</h1>
        <a href="#/" className="btn-main">New project</a>
      </div>
      <label className="flex w-fit items-center gap-2 text-dim">
        <input type="checkbox" className="!w-auto accent-accent" checked={archived} onChange={(e) => setArchived(e.target.checked)} />Show archived
      </label>
      <Problem>{error}</Problem>
      {data?.length === 0 && <p className="panel text-dim">No projects yet. Choose New project to start one.</p>}
      <ul className="grid gap-4 md:grid-cols-2">
        {data?.map((p) => (
          <li key={p.id}>
            <a href={`#/projects/${p.id}`} className="panel block h-full hover:border-accent">
              <div className="flex justify-between gap-3"><h2 className="min-w-0 break-words font-semibold">{p.name}</h2><StatusText status={p.status} /></div>
              <p className="mt-2 line-clamp-3 text-dim">{p.description || 'No description'}</p>
              <p className="mt-3 text-dim">Changed {when(p.updated_at)}</p>
            </a>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function ProjectPage({ id }: { id: string }) {
  const project = useLoad<Project>(`/projects/${id}`)
  const events = useLoad<LogEvent[]>(`/events?project_id=${id}`)
  const { busy, error, submit } = useAction()
  const p = project.data
  if (!p) return <Problem>{project.error}</Problem>

  const save = submit(async (form) => {
    const disciplines = form.disciplines.split(',').map((d) => d.trim()).filter(Boolean)
    // Send only what the user changed, so a plan that finished meanwhile is not undone.
    const changes = Object.entries({ ...form, disciplines }).filter(([k, v]) => String(v) !== String(p[k as keyof Project]))
    await call(`/projects/${id}`, 'PATCH', Object.fromEntries(changes))
    await Promise.all([project.reload(), events.reload()])
  })

  return (
    <div className="space-y-6">
      <a href="#/projects" className="text-accent hover:underline">All projects</a>
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h1 className="min-w-0 break-words text-2xl font-semibold">{p.name}</h1><StatusText status={p.status} />
      </div>
      <PlanSection id={id} changed={() => { void project.reload(); void events.reload() }} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Project details">
          <form onSubmit={save} className="space-y-3">
            <Field label="Name"><input name="name" defaultValue={p.name} required maxLength={120} /></Field>
            <Field label="Description"><textarea name="description" rows={6} defaultValue={p.description} maxLength={20000} /></Field>
            <Field label="Engineering disciplines" hint="Separate with commas"><input name="disciplines" defaultValue={p.disciplines.join(', ')} /></Field>
            <Field label="Status"><select key={p.status} name="status" defaultValue={p.status}>{STATUSES.map((s) => <option key={s} value={s}>{words(s)}</option>)}</select></Field>
            <Problem>{error}</Problem>
            <button className="btn-main" disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button>
          </form>
        </Panel>
        <div className="space-y-6">
          <Panel title="Project folder"><p className="break-all font-mono text-dim">{p.folder}</p></Panel>
          <Panel title="History">{events.data && <EventList events={events.data} />}</Panel>
        </div>
      </div>
    </div>
  )
}
