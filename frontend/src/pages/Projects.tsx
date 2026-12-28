import { useState } from 'react'
import { STATUSES, useLoad, type Agent, type Project } from '../api'
import { NewProjectForm } from '../components/NewProjectForm'
import { agentName, Progress, stage } from '../components/Progress'
import { ago, Empty, Loading, Page, Panel, Problem, StatusText, when, words } from '../ui'
import { useWork } from '../work'

const SORT: Record<string, [string, (a: Project, b: Project) => number]> = {
  changed: ['Last changed', (a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at)],
  name: ['Name', (a, b) => a.name.localeCompare(b.name)],
  created: ['Created', (a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)],
}
const COLUMNS = ['Project', 'Status', 'Tasks', 'Agents', 'Results', 'Created', 'Last changed']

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
    <Page title="Projects" about={rows && shown && rows.length > 0 && `${shown.length} of ${rows.length} shown`}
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
          <div className="panel overflow-x-auto !p-0">
            <table className="w-full min-w-[68rem] text-left">
              <thead><tr className="border-b border-line">{COLUMNS.map((c) => <th key={c} scope="col" className="label px-3 py-2">{c}</th>)}</tr></thead>
              <tbody className="divide-y divide-line/60">
                {shown.map(({ work: w, ...p }) => {
                  const team = w && [...new Set(w.tasks.map((t) => agentName(agents.data, t.agent)))].join(', ')
                  return (
                    <tr key={p.id} className="align-top hover:bg-raised/40">
                      <th scope="row" className="min-w-64 px-3 py-2.5 font-normal">
                        <a href={`#/projects/${p.id}`} className="link break-words font-semibold">{p.name}</a>
                        <p className="line-clamp-2 break-words text-dim">{p.description || 'No description'}</p>
                        {p.disciplines.length > 0 && <p className="mt-0.5 text-xs text-dim"><span className="sr-only">Disciplines: </span>{p.disciplines.join(' · ')}</p>}
                      </th>
                      <td className="w-56 px-3 py-2.5"><StatusText status={p.status} />{w && <p className="line-clamp-2 break-words text-xs text-dim" title={stage(w)}>{stage(w)}</p>}</td>
                      <td className="w-40 px-3 py-2.5">{w?.tasks.length ? <Progress tasks={w.tasks} label={p.name} />
                        : <span className="text-dim">{w ? 'None yet' : p.status === 'ARCHIVED' ? 'Open it to see them' : '–'}</span>}</td>
                      <td className="w-56 px-3 py-2.5 text-xs text-dim"><p className="line-clamp-3" title={team}>{team || '–'}</p></td>
                      <td className="px-3 py-2.5 font-mono text-xs leading-5">{w ? w.results.length : '–'}</td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-xs leading-5 text-dim"><time dateTime={p.created_at} title={when(p.created_at)}>{new Date(p.created_at).toLocaleDateString([], { dateStyle: 'medium' })}</time></td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-xs leading-5 text-dim"><time dateTime={p.updated_at} title={when(p.updated_at)}>{ago(p.updated_at)}</time></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-dim">Tasks, agents and results are those of the latest plan.</p>
        </>
      )}
    </Page>
  )
}
