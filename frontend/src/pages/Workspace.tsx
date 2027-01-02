import { lazy, Suspense, useId, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react'
import { call, useLoad, useOnChange, type Agent, type Artifact, type Circuit, type LogEvent, type Result, type Task } from '../api'
import type { Picking } from '../components/CircuitDiagram'
import { FileViewer } from '../components/FileViewer'
import { ArtifactNavigator } from '../components/ArtifactNavigator'
import { AgentIcon, familyColor } from '../components/Family'
import { Icon } from '../components/Icon'
import { Proof } from '../components/Proof'
import { WorkflowGraph } from '../components/WorkflowGraph'
import { ago, Badge, Empty, Field, Loading, Page, Panel, Problem, Tabs, TaskBadge, typeName, when, words } from '../ui'
import { useWork } from '../work'
import { EventList } from './CommandCenter'
import { SystemsView } from './DesignViews'
import { TaskDetails, TaskRow, tabOf } from './Plan'
import { SECTIONS, Versions } from './ProjectWorkspace'
import { About, ArtifactPanel, Source } from './Results'
import { outcomes, Outcomes } from './Testing'
import { BuildView, CaseView, ChatView, CodeView, SimulateView } from './VisualViews'

const ProjectBoard = lazy(() => import('../components/electronics/Board').then((m) => ({ default: m.Board })))

const link = (project: string, id: string) => `#/workspace/${encodeURIComponent(project)}/${encodeURIComponent(id)}`

function download(a: Artifact) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(a, null, 2)], { type: 'application/json' }))
  Object.assign(document.createElement('a'), { href: url, download: `${a.type}-version-${a.version}.json` }).click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}


// --- the areas around the document ---

type Side = 'left' | 'right' | 'bottom'
type Desk = Record<Side, { size: number; open: boolean }>
const DESK = 'dagsmith-desk'
const SIZE: Record<Side, { start: number; min: number; max: number }> = { left: { start: 256, min: 192, max: 400 }, right: { start: 288, min: 224, max: 440 }, bottom: { start: 192, min: 96, max: 480 } }
const within = (side: Side, size: number) => Math.min(SIZE[side].max, Math.max(SIZE[side].min, Math.round(size)))

/** The sizes you chose. A stored value that makes no sense is ignored. */
function savedDesk(): Desk {
  let found: Partial<Desk> | null = null
  try { found = JSON.parse(localStorage.getItem(DESK) ?? '{}') } catch { /* not ours */ }
  const one = (side: Side) => ({ size: within(side, Number(found?.[side]?.size) || SIZE[side].start), open: found?.[side]?.open ?? side !== 'bottom' }) // the drawing needs the height more
  return { left: one('left'), right: one('right'), bottom: one('bottom') }
}

/** Drag it, or use the arrow keys. It moves the way the arrow points, so the right and bottom areas grow the other way. */
function Handle({ side, title, size, resize }: { side: Side; title: string; size: number; resize: (size: number) => void }) {
  const from = useRef<{ at: number; size: number }>(undefined)
  const flat = side === 'bottom', way = side === 'left' ? 1 : -1
  const at = (e: PointerEvent) => (flat ? e.clientY : e.clientX)
  const key = (e: KeyboardEvent) => {
    const step = { [flat ? 'ArrowDown' : 'ArrowRight']: way * 16, [flat ? 'ArrowUp' : 'ArrowLeft']: way * -16, Home: -1e4, End: 1e4 }[e.key]
    if (!step) return
    e.preventDefault()
    resize(within(side, size + step))
  }
  return (
    <div role="separator" tabIndex={0} aria-label={`Size of ${title.toLowerCase()}`} aria-orientation={flat ? 'horizontal' : 'vertical'} aria-valuenow={size} aria-valuemin={SIZE[side].min} aria-valuemax={SIZE[side].max} aria-valuetext={`${size} pixels`}
      onKeyDown={key} onLostPointerCapture={() => { from.current = undefined }}
      onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); from.current = { at: at(e), size } }}
      onPointerMove={(e) => { if (from.current) resize(within(side, from.current.size + way * (at(e) - from.current.at))) }}
      className={`absolute hidden touch-none rounded transition-colors select-none hover:bg-accent/40 focus-visible:bg-accent/40 @min-[68rem]:block ${{ left: 'inset-y-0 -right-2.5 w-2.5 cursor-col-resize', right: 'inset-y-0 -left-2.5 w-2.5 cursor-col-resize', bottom: 'inset-x-0 -top-2.5 h-2.5 cursor-row-resize' }[side]}`} />
  )
}

function Area({ side, title, desk, set, children }: { side: Side; title: string; desk: Desk; set: (desk: Desk) => void; children: ReactNode }) {
  const id = useId(), { size, open } = desk[side]
  return (
    <section aria-label={title} className={`relative flex min-h-0 min-w-0 flex-col rounded-lg border border-line bg-panel ${side === 'bottom' ? '@min-[68rem]:col-span-full' : ''}`}>
      <h2 className="shrink-0">
        <button type="button" className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left hover:bg-raised/60" title={open ? `Close ${title.toLowerCase()}` : `Open ${title.toLowerCase()}`} aria-expanded={open} aria-controls={open ? id : undefined} onClick={() => set({ ...desk, [side]: { size, open: !open } })}>
          <Icon name={open === (side === 'left') ? 'left' : 'right'} className={`size-4 text-dim ${side === 'bottom' ? 'rotate-90' : ''}`} />
          <span className={open || side === 'bottom' ? '' : '@min-[68rem]:sr-only'}>{title}</span>
        </button>
      </h2>
      {open && <div id={id} className={`min-h-0 flex-1 space-y-4 overflow-y-auto px-3 pt-1 pb-3 ${side === 'right' ? '' : '@max-[68rem]:max-h-96'}`}>{children}</div>}
      {open && <Handle side={side} title={title} size={size} resize={(to) => set({ ...desk, [side]: { size: to, open } })} />}
    </section>
  )
}

const Part = ({ title, children }: { title: string; children: ReactNode }) => <section className="space-y-1"><h3 className="label">{title}</h3>{children}</section>

// --- left: results by place, and the tasks ---

function Contents({ project, results, tasks, shown, chosen, choose, onResult }: { project: string; results: Result[]; tasks: Task[]; shown?: Artifact; chosen?: string; choose: (id: string) => void; onResult: () => void }) {
  const newest = results.filter((r, i) => results.findIndex((x) => x.type === r.type) === i)
  return (
    <>
      {[['plan', 'Requirements and plan'], ...SECTIONS].map(([key, label]) => {
        const mine = newest.filter((r) => tabOf(r.type) === key)
        return mine.length > 0 && (
          <Part key={key} title={label}>
            <ul>{mine.map((r) => (
              <li key={r.id}>
                <a href={link(project, r.id)} onClick={onResult} aria-current={r.type === shown?.type ? 'true' : undefined} className="block border-l-2 border-transparent px-2 py-1 hover:bg-raised/60 focus-visible:-outline-offset-2 aria-[current]:border-accent aria-[current]:bg-raised">
                  <span className="block break-words font-medium">{typeName(r.type)}</span>
                  <span className="block text-xs text-dim">Version {r.version}, {words(r.state).toLowerCase()}</span>
                  {r.needs_decision && <span className="text-xs"><Badge tone="warn" open>Decision waits for you</Badge></span>}
                </a>
              </li>
            ))}</ul>
          </Part>
        )
      })}
      {!results.length && <p className="text-dim">The latest plan has no results yet.</p>}
      {tasks.length > 0 && (
        <Part title="Tasks of the latest plan">
          <ul>{tasks.map((t) => (
            <li key={t.id}>
              <button type="button" aria-pressed={t.id === chosen} onClick={() => choose(t.id)} className="block w-full border-l-2 border-transparent px-2 py-1 text-left hover:bg-raised/60 focus-visible:-outline-offset-2 aria-pressed:border-accent aria-pressed:bg-raised">
                <span className="block break-words">{t.title}</span><span className="text-xs"><TaskBadge status={t.status} /></span>
              </button>
            </li>
          ))}</ul>
        </Part>
      )}
    </>
  )
}

// --- right: what is known about the chosen thing ---

/** The numbers behind one part, from the research that the circuit was drawn after. */
function PartFacts({ circuit, picked, research, project }: { circuit: Circuit; picked: string; research?: Extract<Artifact, { type: 'ResearchReport' }>; project: string }) {
  if (!picked.startsWith('part ')) return <p className="text-dim">{picked ? 'A net is chosen. Choose a part to see its facts.' : 'Choose a part in a drawing to see where its numbers come from.'}</p>
  const ref = picked.slice(5), c = circuit.components.find((x) => x.ref === ref)
  const found = c?.part ? research?.content.parts.find((p) => p.id === c.part) : undefined
  return (
    <div className="space-y-2">
      <p><span className="font-mono text-xs text-accent">{ref}</span> <b className="break-words">{c?.name ?? 'Not in the parts list'}</b></p>
      {found ? (
        <>
          <ul className="divide-y divide-line">{Object.values(found.facts).map((f, i) => (
            <li key={i} className="space-y-0.5 py-1.5">
              <p className="break-words">{f.meaning}</p>
              {!f.confirmed && <Badge tone="warn" open>Not confirmed</Badge>}
              {f.quote && <p className="text-xs text-dim"><q className="font-mono break-words">{f.quote}</q></p>}
              {f.source && <a href={f.source} target="_blank" rel="noreferrer" className="link text-xs">Source{f.page ? `, page ${f.page}` : ''}</a>}
            </li>
          ))}</ul>
          {found.note && <p className="break-words">{found.note}</p>}
          <p className="text-xs text-dim">From <a className="link" href={link(project, research!.id)}>parts and sources, version {research!.version}</a>. Numbers from a document, not measured.</p>
        </>
      ) : c && <p className="text-dim">{c.part === undefined ? 'This circuit does not record where the part comes from.' : c.part ? 'Its research was not found in this project.' : 'Any maker will do, so no document was read for it.'}</p>}
    </div>
  )
}

function Inspector({ project, a, versions, all, task, agents, retry, picked }: { project: string; a: Artifact; versions: Artifact[]; all: Artifact[]; task?: Task; agents?: Agent[]; retry: (t: Task) => Promise<void>; picked: string }) {
  // The list is newest first, so this is the last research from before the circuit.
  const research = all.find((x): x is Extract<Artifact, { type: 'ResearchReport' }> => x.type === 'ResearchReport' && x.created_at <= a.created_at)
  return (
    <>
      {a.type === 'CircuitDesign' && <Part title="Chosen part"><div aria-live="polite"><PartFacts circuit={a.content} picked={picked} research={research} project={project} /></div></Part>}
      <Part title="About"><About a={a} /></Part>
      <Part title="Proof"><Proof a={a} /></Part>
      {versions.length > 1 && (
        <Part title="All versions">
          <ul>{[...versions].reverse().map((v) => <li key={v.id}><a className="link aria-[current]:font-semibold aria-[current]:text-text" aria-current={v === a ? 'true' : undefined} href={link(project, v.id)}>Version {v.version}</a> <span className="text-xs text-dim">{when(v.created_at)}</span></li>)}</ul>
        </Part>
      )}
      <Part title="Task behind it">{task ? <TaskDetails t={task} agents={agents} retry={retry} /> : <p className="text-dim">Its task is not in the latest plan.</p>}</Part>
    </>
  )
}

// --- bottom: what happened ---

function Log({ project, tasks, all, results, agents, retry }: { project: string; tasks: Task[]; all: Artifact[]; results: Artifact[]; agents?: Agent[]; retry: (t: Task) => Promise<void> }) {
  const [tab, open] = useState('activity')
  const events = useLoad<LogEvent[]>(`/events?project_id=${encodeURIComponent(project)}&limit=200`)
  useOnChange(`${all.length} ${tasks.map((t) => t.status).join()}`, events.reload)
  const failed = tasks.filter((t) => t.status === 'failed'), wrong = events.data?.filter((e) => e.outcome === 'failed') ?? []
  const tested = results.filter((a) => outcomes(a).length)
  const list = (shown: LogEvent[]) => events.data ? <EventList events={shown} /> : !events.error && <Loading what="Loading events" />
  const note = (n: number) => n > 0 && <span className="text-xs text-dim">{n}</span>
  return (
    <>
      <Problem retry={events.reload}>{events.error}</Problem>
      <Tabs label="What happened in this project" value={tab} onChange={open} tabs={[
        { id: 'activity', label: 'Activity', content: <>{list(events.data ?? [])}{events.data?.length === 200 && <p className="mt-2 text-dim">Only the last 200 events are shown.</p>}</> },
        { id: 'tests', label: 'Tests', note: note(tested.length), content: tested.length ? <Outcomes project={project} artifacts={tested} /> : <p className="text-dim">The latest plan has no simulation or test yet.</p> },
        { id: 'errors', label: 'Errors', note: note(failed.length + wrong.length), content: failed.length + wrong.length ? (
          <div className="grid items-start gap-5 @4xl:grid-cols-2">
            {failed.length > 0 && <Part title="Failed tasks"><ul className="divide-y divide-line">{failed.map((t) => <li key={t.id} className="py-2"><TaskRow t={t} agents={agents} retry={retry} /></li>)}</ul></Part>}
            {wrong.length > 0 && <Part title="Failed steps in the last 200 events"><EventList events={wrong} /></Part>}
          </div>
        ) : events.data ? <p className="text-dim">No failed task in the latest plan, and no failed step in the last 200 events.</p> : <p className="text-dim">No failed task in the latest plan. The events are not here yet.</p> },
        { id: 'history', label: 'History', note: note(all.length), content: <Versions id={project} artifacts={all} tasks={tasks} /> },
      ]} />
    </>
  )
}

// --- the page ---

/** One project: its results and tasks, the chosen document, what is known about it, and what happened. */
function ProjectDesk({ project, id }: { project: string; id?: string }) {
  const loaded = useLoad<Artifact[]>(`/projects/${encodeURIComponent(project)}/artifacts`)
  const agents = useLoad<Agent[]>('/agents').data
  const work = useWork()
  const [desk, setDesk] = useState(savedDesk)
  const [tab, setTab] = useState(id ? 'document' : 'workflow')
  const [taskId, setTask] = useState<string>()
  const [picked, pick] = useState('')
  const { data, error, reload } = loaded
  const home = work.projects?.find((p) => p.id === project)
  useOnChange(home?.results.map((r) => `${r.id} ${r.needs_decision}`).join() ?? '', reload)
  useOnChange(id ?? '', () => { setTab(id ? 'document' : 'workflow'); setTask(undefined); pick('') })

  const all = data ?? [], tasks = home?.tasks ?? []
  const a = all.find((x) => x.id === id)
  const latest = all.filter((x) => !home || tasks.some((t) => t.id === x.task_id)).filter((x, i, list) => list.findIndex((y) => y.type === x.type) === i)
  const versions = all.filter((x) => x.type === a?.type).sort((x, y) => x.version - y.version)
  const systems = latest.find((x) => x.type === 'SystemsReport')
  const task = tasks.find((t) => t.id === taskId)
  const refresh = async () => { await Promise.all([reload(), work.reload()]) }
  const retry = async (t: Task) => { await call(`/tasks/${t.id}/retry`, 'POST'); await refresh() }
  const save = (next: Desk) => { localStorage.setItem(DESK, JSON.stringify(next)); setDesk(next) }
  const choose = (t: string) => {
    setTask(t === taskId ? undefined : t)
    if (!desk.right.open) save({ ...desk, right: { ...desk.right, open: true } }) // its details are there
  }
  const shared: Picking = { picked, pick }

  function reading() {
    if (!id) return <Empty>Choose a result from the list to read it.</Empty>
    if (!data) return error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the result" lines={6} />
    if (!a && error) return <Problem retry={reload}>{error}</Problem>
    if (!a && home?.results.some((r) => r.id === id)) return <Loading what="Loading the result" lines={6} /> // new, and on its way
    if (!a) return <Problem>This result was not found in the project. Choose another one from the list.</Problem>
    const at = versions.indexOf(a), newest = versions[versions.length - 1]
    const older = a !== newest, oldPlan = !!home && !tasks.some((t) => t.id === a.task_id)
    const step = (to: Artifact | undefined, label: string) => to
      ? <a className="btn" href={link(project, to.id)}>{label}</a> : <button type="button" className="btn" disabled>{label}</button>
    return (
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          {versions.length > 1 && <>{step(versions[at - 1], 'Previous version')}<span className="text-dim">Version {a.version}, newest is {newest.version}</span>{step(versions[at + 1], 'Next version')}</>}
          <button type="button" className="btn ml-auto" onClick={() => download(a)}><Icon name="download" />Download as JSON</button>
        </div>
        {(older || oldPlan) && (
          <p role="note" className="rounded-md border border-warn/60 bg-warn/10 px-3 py-2">
            {older && <>This is an older version. <a className="link" href={link(project, newest.id)}>Open version {newest.version}</a>. </>}
            {oldPlan && 'This result belongs to an older plan. The project was planned again after it. '}
            You can read it, but not approve it.
          </p>
        )}
        <ArtifactPanel key={a.id} a={older || oldPlan ? { ...a, needs_decision: false } : a} decided={refresh} shared={shared} beside={desk.right.open} />
      </div>
    )
  }

  const tabs = [
    { id: 'document', label: a ? typeName(a.type) : 'Document', content: reading() },
    { id: 'chat', label: 'Chat', content: <ChatView project={project} /> },
    { id: 'build', label: 'Build', content: !data ? (error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading designs" />) : <BuildView project={project} artifacts={latest} /> },
    { id: 'simulate', label: 'Simulate', content: !data ? (error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading simulations" />) : <SimulateView project={project} artifacts={latest} /> },
    { id: 'code', label: 'Code', content: <CodeView project={project} /> },
    { id: 'pcb', label: 'PCB', content: <Suspense fallback={<Loading what="Loading PCB workspace" />}><ProjectBoard projectId={project} /></Suspense> },
    { id: 'case', label: 'Case', content: <CaseView project={project} artifacts={latest} /> },
    { id: 'workflow', label: 'Workflow', content: !work.projects ? (work.error ? <Problem retry={work.reload}>{work.error}</Problem> : <Loading what="Loading tasks" />)
      : tasks.length ? <WorkflowGraph tasks={tasks} agents={agents} selected={taskId} onSelect={(t) => choose(t.id)} />
        : <Empty action={<a className="btn" href={`#/projects/${encodeURIComponent(project)}`}>Open the project</a>}>{home ? 'No plan yet. Plan this project to see its tasks here.' : 'This project is not among the active projects, so it has no live tasks.'}</Empty> },
    ...(systems?.type === 'SystemsReport' && systems !== a ? [{ id: 'systems', label: 'Systems', content: <Panel title="Traceability and power" className="@container"><div className="space-y-4"><SystemsView c={systems.content} /><Source a={systems} /></div></Panel> }] : []),
    { id: 'files', label: 'Files', content: <FileViewer projectId={project} /> },
  ]
  const right = !!a || !!task
  const wide = (side: Side) => (desk[side].open ? `${desk[side].size}px` : '2.5rem')

  return (
    <Page title="Engineering workbench" about={<nav aria-label="Project context" className="flex flex-wrap items-center gap-2 text-sm">
      <a className="link" href="#/projects">All projects</a><span aria-hidden>/</span>
      <a className="link" href={`#/projects/${encodeURIComponent(project)}`}>{home?.name ?? 'Project'}</a><span aria-hidden>/</span><span>Workspace</span>
    </nav>} action={<a className="btn" href={`#/projects/${encodeURIComponent(project)}`}>Open the project</a>}>
      {work.projects && !home && <p role="note" className="text-dim">This project is not among the active projects, so Dagsmith cannot say here if a result is from its latest plan.</p>}
      {data && <Problem retry={reload}>{error}</Problem>}
      {/* The width of this box decides, not the window: below 68rem the areas stand below each other and the page scrolls. */}
      <div className="@container">
        <div style={{ '--cols': `${wide('left')} minmax(0,1fr)${right ? ` ${wide('right')}` : ''}`, '--low': wide('bottom') } as CSSProperties}
          className="grid grid-cols-1 gap-2.5 @min-[68rem]:h-[calc(100dvh-11rem)] @min-[68rem]:min-h-[34rem] @min-[68rem]:grid-cols-(--cols) @min-[68rem]:grid-rows-[minmax(0,1fr)_var(--low)]">
          <Area side="left" title="Results and tasks" desk={desk} set={save}>
            <Field label="Project">
              <select value={project} onChange={(e) => { location.hash = `#/workspace/${encodeURIComponent(e.target.value)}` }}>
                <option value="">All projects</option>{!home && <option value={project}>This project</option>}{work.projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </Field>
            <ArtifactNavigator project={project} artifacts={data} error={error} retry={reload} onOpen={() => { setTab('document'); setTask(undefined) }}>
              {!work.projects && !data ? !work.error && !error && <Loading what="Loading the results" />
                : <Contents project={project} results={home?.results ?? all} tasks={tasks} shown={a} chosen={taskId} choose={choose} onResult={() => { setTab('document'); setTask(undefined) }} />}
            </ArtifactNavigator>
          </Area>
          <div key={id} role="region" aria-label="Document" className="min-w-0 p-0.5 @min-[68rem]:overflow-y-auto"><Tabs label="Views" tabs={tabs} value={tab} onChange={setTab} /></div>
          {right && (
            <Area side="right" title="Inspector" desk={desk} set={save}>
              {task ? (
                <Part title="Chosen task">
                  <TaskDetails t={task} agents={agents} retry={retry} result={latest.filter((x) => x.task_id === task.id && x !== a).map((x) => link(project, x.id))[0]} />
                  <button type="button" className="btn" onClick={() => { setTask(undefined); if (a) setTab('document') }}>{a ? 'Back to the document' : 'Close the task'}</button>
                </Part>
              ) : a && <Inspector project={project} a={a} versions={versions} all={all} task={tasks.find((t) => t.id === a.task_id)} agents={agents} retry={retry} picked={picked} />}
            </Area>
          )}
          <Area side="bottom" title="Activity, tests, errors and history" desk={desk} set={save}><Log project={project} tasks={tasks} all={all} results={latest} agents={agents} retry={retry} /></Area>
        </div>
      </div>
    </Page>
  )
}

/** Results of every project in one list. */
function AllResults() {
  const { projects, error, reload } = useWork()
  const [only, setOnly] = useState('')
  const [type, setType] = useState('')
  const [search, setSearch] = useState('')
  const all = (projects ?? []).flatMap((p) => p.results.map((r) => ({ ...r, project: p }))).sort((a, b) => b.created_at.localeCompare(a.created_at))
  const text = search.trim().toLowerCase()
  const shown = all.filter((r) => (!only || r.project.id === only) && (!type || r.type === type)
    && `${r.project.name} ${typeName(r.type)} ${words(r.author)} ${words(r.state)}`.toLowerCase().includes(text))
  const filtered = Boolean(only || type || search)
  const clear = () => { setOnly(''); setType(''); setSearch('') }

  return (
    <Page art="workspace" title="Results" about="Choose a result to open it with its project, its proof and its history."
      action={only && <a className="btn-main" href={`#/workspace/${encodeURIComponent(only)}`}>Open this project here</a>}>
      <section aria-label="Results" className="panel min-w-0 space-y-3">
        <div role="search" aria-label="Filter results" className="grid gap-2 rounded-md border border-line bg-ink/30 p-3 sm:grid-cols-3">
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
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p role="status" className="text-xs text-dim">{shown.length} of {all.length} results from the latest plans</p>
              {filtered && <button type="button" className="btn-quiet text-xs" onClick={clear}>Clear filters</button>}
            </div>
            {!shown.length && <Empty action={<button type="button" className="btn" onClick={clear}>Clear search and filters</button>}>No result matches those filters.</Empty>}
            <ul className="grid gap-2 sm:grid-cols-2">
              {shown.map((r) => (
                <li key={r.id}>
                  <a href={link(r.project.id, r.id)} className="card grid min-h-20 grid-cols-[2.5rem_minmax(0,1fr)_auto] items-center gap-x-3">
                    <span className={`row-span-2 grid size-10 place-items-center rounded-md border border-current/40 bg-current/10 ${r.state === 'problems_found' ? 'text-bad' : r.needs_decision ? 'text-warn' : ''}`} style={r.state === 'problems_found' || r.needs_decision ? undefined : { color: familyColor(r.author) }}><AgentIcon agent={r.author} plain className="size-5" /></span>
                    <span className="block min-w-0 break-words font-display text-base font-semibold">{typeName(r.type)}</span>
                    <span className="row-span-2 text-right text-xs text-dim">{ago(r.created_at)}</span>
                    <span className="block truncate text-xs text-dim">{r.project.name}, version {r.version} · {words(r.state)}</span>
                    {r.needs_decision && <span className="text-xs"><Badge tone="warn" open>Decision waits for you</Badge></span>}
                  </a>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </Page>
  )
}

/** `project` and `result` come from the address: #/workspace/<project>/<artifact>. */
export function Workspace({ project, result }: { project?: string; result?: string }) {
  const { projects } = useWork()
  if (!project) return <AllResults />
  // Without a result the drawing opens, because it shows the most.
  const drawing = projects?.find((p) => p.id === project)?.results.find((r) => r.type === 'CircuitDesign')?.id
  return <ProjectDesk key={project} project={project} id={result ?? drawing} />
}
