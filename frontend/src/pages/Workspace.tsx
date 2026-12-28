import { useState } from 'react'
import { useLoad, useOnChange, type Artifact } from '../api'
import { Icon } from '../components/Icon'
import { ago, Badge, Empty, Field, Loading, Page, Problem, typeName, words } from '../ui'
import { useWork } from '../work'
import { ArtifactPanel } from './Results'

const link = (project: string, id: string) => `#/workspace/${encodeURIComponent(project)}/${encodeURIComponent(id)}`

function download(a: Artifact) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(a, null, 2)], { type: 'application/json' }))
  Object.assign(document.createElement('a'), { href: url, download: `${a.type}-version-${a.version}.json` }).click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

/** One result with its versions. Loads every version of the project, so older ones open too. */
function Chosen({ project, id }: { project: string; id: string }) {
  const { data, error, reload } = useLoad<Artifact[]>(`/projects/${project}/artifacts`)
  const work = useWork()
  const home = work.projects?.find((p) => p.id === project)
  useOnChange(home?.results.map((r) => `${r.id} ${r.needs_decision}`).join() ?? '', reload)
  if (!data) return error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the result" lines={6} />
  const a = data.find((x) => x.id === id)
  if (!a && error) return <Problem retry={reload}>{error}</Problem>
  if (!a && home?.results.some((r) => r.id === id)) return <Loading what="Loading the result" lines={6} /> // new, and on its way
  if (!a) return <Problem>This result was not found in the project. Choose another one from the list.</Problem>

  const versions = data.filter((x) => x.type === a.type).sort((x, y) => x.version - y.version)
  const at = versions.indexOf(a), newest = versions[versions.length - 1]
  const older = a !== newest, oldPlan = !!home && !home.tasks.some((t) => t.id === a.task_id)
  const step = (to: Artifact | undefined, label: string) => to
    ? <a className="btn" href={link(project, to.id)}>{label}</a> : <button type="button" className="btn" disabled>{label}</button>

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="min-w-0 break-words font-medium">{home?.name}</p>
        <div className="flex flex-wrap items-center gap-2">
          {versions.length > 1 && <>{step(versions[at - 1], 'Previous version')}<span className="text-dim">Version {a.version}, newest is {newest.version}</span>{step(versions[at + 1], 'Next version')}</>}
          <a className="btn" href={`#/projects/${encodeURIComponent(project)}`}>Open the project</a>
          <button type="button" className="btn" onClick={() => download(a)}><Icon name="download" />Download as JSON</button>
        </div>
      </div>
      {(older || oldPlan) && (
        <p role="note" className="rounded-md border border-warn/60 bg-warn/10 px-3 py-2">
          {older && <>This is an older version. <a className="link" href={link(project, newest.id)}>Open version {newest.version}</a>. </>}
          {oldPlan && 'This result belongs to an older plan. The project was planned again after it. '}
          You can read it, but not approve it.
        </p>
      )}
      {work.projects && !home && <p role="note" className="text-dim">This project is not among the active projects, so Dagsmith cannot say here if this is from its latest plan.</p>}
      <ArtifactPanel key={a.id} a={older || oldPlan ? { ...a, needs_decision: false } : a} decided={async () => { await Promise.all([reload(), work.reload()]) }} />
    </div>
  )
}

/** Results of every project in one place. `project` and `result` come from the address: #/workspace/<project>/<artifact>. */
export function Workspace({ project, result }: { project?: string; result?: string }) {
  const { projects, error, reload } = useWork()
  const [only, setOnly] = useState(result ? '' : (project ?? ''))
  const [type, setType] = useState('')
  const [search, setSearch] = useState('')
  const all = (projects ?? []).flatMap((p) => p.results.map((r) => ({ ...r, project: p }))).sort((a, b) => b.created_at.localeCompare(a.created_at))
  const text = search.trim().toLowerCase()
  const shown = all.filter((r) => (!only || r.project.id === only) && (!type || r.type === type)
    && `${r.project.name} ${typeName(r.type)} ${words(r.author)} ${words(r.state)}`.toLowerCase().includes(text))

  return (
    <Page title="Engineering workspace" about="Read the results of every project and see how far each one was checked.">
      <div className="grid items-start gap-5 lg:grid-cols-[18rem_minmax(0,1fr)]">
        <section aria-label="Results" className="panel min-w-0 space-y-3 lg:sticky lg:top-0">
          <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-1">
            <Field label="Search"><input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Project, type, agent or state" /></Field>
            <Field label="Project">
              <select value={only} onChange={(e) => setOnly(e.target.value)}><option value="">All projects</option>{projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
            </Field>
            <Field label="Type">
              <select value={type} onChange={(e) => setType(e.target.value)}><option value="">All types</option>{[...new Set(all.map((r) => r.type))].sort().map((t) => <option key={t} value={t}>{typeName(t)}</option>)}</select>
            </Field>
          </div>
          {!projects ? (error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the results" />) : !all.length ? (
            <Empty action={<a className="btn" href="#/projects">Open projects</a>}>No results yet. Plan a project, and what the agents make appears here.</Empty>
          ) : (
            <>
              <p role="status" className="text-xs text-dim">{shown.length} of {all.length} results from the latest plans</p>
              <ul className="max-h-64 divide-y divide-line overflow-y-auto lg:max-h-[calc(100dvh-24rem)]">
                {shown.map((r) => (
                  <li key={r.id}>
                    <a href={link(r.project.id, r.id)} aria-current={r.id === result ? 'true' : undefined} className="block border-l-2 border-transparent px-2 py-2 hover:bg-raised/60 focus-visible:-outline-offset-2 aria-[current]:border-accent aria-[current]:bg-raised">
                      <span className="block break-words font-medium">{typeName(r.type)}</span>
                      <span className="block truncate text-xs text-dim">{r.project.name}, version {r.version}</span>
                      <span className="block text-xs text-dim">{words(r.state)}, {ago(r.created_at)}</span>
                      {r.needs_decision && <span className="text-xs"><Badge tone="warn" open>Decision waits for you</Badge></span>}
                    </a>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
        <div className="min-w-0">
          {project && result ? <Chosen key={project} project={project} id={result} /> : <Empty>Choose a result from the list to read it.</Empty>}
        </div>
      </div>
    </Page>
  )
}
