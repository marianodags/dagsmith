import { useState } from 'react'
import { STATUSES, useLoad, type Agent, type Project } from '../api'
import { NewProjectForm } from '../components/NewProjectForm'
import { agentName, Progress, stage } from '../components/Progress'
import { kindOfProject } from '../lifecycle'
import { ago, Badge, Empty, Loading, Page, Panel, Problem, StatusText, when, words } from '../ui'
import { useWork } from '../work'

const SORT: Record<string, [string, (a: Project, b: Project) => number]> = {
  changed: ['Last changed', (a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at)],
  name: ['Name', (a, b) => a.name.localeCompare(b.name)],
  created: ['Created', (a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)],
}

export function Projects() {
  const [archived, setArchived] = useState(false)
  const [making, setMaking] = useState(false)
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [discipline, setDiscipline] = useState('')
  const [sort, setSort] = useState('changed')
  const { data, error, reload } = useLoad<Project[]>(`/projects?archived=${archived}`)
  const agents = useLoad<Agent[]>('/agents')
  const work = useWork()

  // The shared work is fresher than the list, which is loaded once.
  const rows = data?.map((p) => {
    const w = work.projects?.find((x) => x.id === p.id)
    return { ...p, status: w?.status ?? p.status, updated_at: w?.updated_at ?? p.updated_at, work: w }
  })
  const statuses = STATUSES.filter((s) => archived || s !== 'ARCHIVED')
  // Models write the same discipline with and without capitals.
  const disciplines = [...new Map(data?.flatMap((p) => p.disciplines.map((d) => [d.toLowerCase(), d] as const)))].sort()
  // A choice that is no longer in its list counts as "all", so nothing hides behind an invisible filter.
  const byStatus = statuses.find((s) => s === status), byDiscipline = disciplines.find(([d]) => d === discipline)?.[0]
  const wanted = search.trim().toLowerCase()
  const shown = rows?.filter((p) => (!byStatus || p.status === byStatus) && (!byDiscipline || p.disciplines.some((d) => d.toLowerCase() === byDiscipline))
    && `${p.name}\n${p.description}`.toLowerCase().includes(wanted)).sort(SORT[sort][1])
  const clear = () => { setSearch(''); setStatus(''); setDiscipline('') }

  return (
    <Page art="projects" title="Projects" about={rows && shown && rows.length > 0 && `${shown.length} of ${rows.length} shown`}
      action={<button type="button" className="btn-main" aria-expanded={making} onClick={() => setMaking(!making)}>New project</button>}>
      {making && <Panel title="Start an invention"><NewProjectForm /></Panel>}
      <Problem retry={() => { void reload(); void agents.reload(); void work.reload() }}>{error ?? agents.error ?? work.error}</Problem>
      <div className="grid items-end gap-3 md:grid-cols-[minmax(0,1fr)_repeat(3,minmax(0,11rem))]">
        <label><span className="label">Search</span><input type="search" value={search} placeholder="Name or description" onChange={(e) => setSearch(e.target.value)} /></label>
        <label><span className="label">Status</span>
          <select value={byStatus ?? ''} onChange={(e) => setStatus(e.target.value)}><option value="">All</option>{statuses.map((s) => <option key={s} value={s}>{words(s)}</option>)}</select></label>
        <label><span className="label">Discipline</span>
          <select value={byDiscipline ?? ''} onChange={(e) => setDiscipline(e.target.value)}><option value="">All</option>{disciplines.map(([d, name]) => <option key={d} value={d}>{name}</option>)}</select></label>
        <label><span className="label">Sort by</span>
          <select value={sort} onChange={(e) => setSort(e.target.value)}>{Object.entries(SORT).map(([id, [label]]) => <option key={id} value={id}>{label}</option>)}</select></label>
      </div>
      <label className="flex w-fit items-center gap-2 text-dim">
        <input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} />Show archived
      </label>
      {!rows && !error && <Loading what="Loading projects" />}
      {rows?.length === 0 && <Empty>{archived ? 'No projects yet. Choose New project to start one.' : 'No active projects. Choose New project to start one, or turn on Show archived.'}</Empty>}
      {rows && rows.length > 0 && shown?.length === 0 && <Empty action={<button type="button" className="btn" onClick={clear}>Clear search and filters</button>}>No project matches.</Empty>}
      {shown && shown.length > 0 && (
        <>
          <ul className="grid gap-4 xl:grid-cols-2">
            {shown.map(({ work: w, ...p }) => {
              const team = w ? [...new Set(w.tasks.map((t) => agentName(agents.data, t.agent)))] : []
              return (
                <li key={p.id} className="panel flex flex-col gap-3 !p-5">
                  <div className="flex items-start justify-between gap-4">
                    <h2 className="min-w-0 !text-xl"><a href={`#/projects/${p.id}`} className="break-words hover:text-accent">{p.name}</a></h2>
                    <StatusText status={p.status} />
                  </div>
                  <p className="line-clamp-2 break-words text-dim">{p.description || 'No description'}</p>
                  <p><Badge tone="dim" open>{kindOfProject(p)}</Badge></p>
                  {w?.tasks.length ? <>
                    <Progress tasks={w.tasks} label={p.name} />
                    <p className="line-clamp-2 break-words" title={stage(w)}>{stage(w)}</p>
                  </> : <p className="text-dim">{w ? 'No plan yet' : p.status === 'ARCHIVED' ? 'Open it to see its tasks' : 'Tasks not loaded'}</p>}
                  {p.disciplines.length > 0 && <ul aria-label="Disciplines" className="flex flex-wrap gap-1.5 text-xs text-dim">
                    {p.disciplines.slice(0, 6).map((d) => <li key={d} className="rounded border border-line px-1.5 py-0.5">{d}</li>)}{p.disciplines.length > 6 && <li className="py-0.5" title={p.disciplines.slice(6).join(', ')}>and {p.disciplines.length - 6} more</li>}
                  </ul>}
                  <div className="mt-auto flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-line/60 pt-3 text-xs text-dim">
                    <p>{w && <><span title={team.join(', ')}>{team.length} agents</span>, {w.results.length} results, </>}changed <time dateTime={p.updated_at} title={`${when(p.updated_at)}. Created ${when(p.created_at)}`}>{ago(p.updated_at)}</time></p>
                    {w && w.results.length > 0 && <a className="link" href={`#/workspace/${p.id}`} aria-label={`Open the workspace of ${p.name}`}>Open the workspace</a>}
                  </div>
                </li>
              )
            })}
          </ul>
          <p className="text-xs text-dim">Tasks, agents and results are those of the latest plan.</p>
        </>
      )}
    </Page>
  )
}
