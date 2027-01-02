import { lazy, Suspense, useEffect, useState } from 'react'
import { call, STATUSES, useLoad, useOnChange, type Agent, type Artifact, type LogEvent, type Project, type Task } from '../api'
import { FileViewer } from '../components/FileViewer'
import { WorkflowGraph } from '../components/WorkflowGraph'
import { Badge, Confirm, Empty, Field, Loading, Page, Panel, Problem, StatusText, Tabs, TASK, TaskBadge, typeName, useAction, when, words } from '../ui'
import { kindOfProject } from '../lifecycle'
import { isActive, useWork, type HardwareRequest } from '../work'
import { EventList } from './CommandCenter'
import { BriefPanel, PLACE, PlanTab, TaskRow, tabOf } from './Plan'
import { ArtifactPanel, Source } from './Results'
const SdlcWorkspace = lazy(() => import('./Sdlc').then((module) => ({ default: module.SdlcWorkspace })))

export const SECTIONS = [['research', 'Research'], ['design', 'Design'], ['build', 'Build'], ['simulation', 'Simulation'], ['testing', 'Testing'], ['audit', 'Audit'], ['documents', 'Documents']]

const Decision = ({ a }: { a: Artifact }) => a.decision && (
  <p className={`break-words ${a.decision.approved ? 'text-good' : 'text-bad'}`}>You {a.decision.approved ? 'approved' : 'rejected'} this, {when(a.decision.at)}. {a.decision.reason}</p>
)

const ResultLink = ({ project, a }: { project: string; a: Artifact }) => <a className="link font-medium" href={`#/workspace/${project}/${a.id}`}>{typeName(a.type)}</a>

const Hardware = ({ request }: { request: HardwareRequest }) => (
  <p>{request.kind === 'upload' ? 'Writing firmware to a board' : 'Reading a board'} {request.outcome === 'approved' ? 'is approved and waits for you to start it' : 'waits for your approval'}. <a className="link" href="#/safety">Open the safety center</a></p>
)

/** What the plan is doing, in one line. */
function stage(tasks: Task[]) {
  const running = tasks.filter((t) => t.status === 'running'), next = tasks.find((t) => t.status === 'pending')
  if (running.length) return `Working now: ${running.map((t) => t.title).join(', ')}.`
  if (next) return `Waiting to start: ${next.title}.`
  if (tasks.every((t) => t.status === 'succeeded')) return 'All tasks of this plan are done. Each result says how far it was checked.'
  const count = (['failed', 'blocked', 'cancelled'] as const).map((s) => [tasks.filter((t) => t.status === s).length, TASK[s].label.toLowerCase()] as const).filter(([n]) => n)
  return `Nothing is running. Tasks: ${count.map(([n, label]) => `${n} ${label}`).join(', ')}.`
}

function why(t: Task) {
  if (t.note) return t.note
  return { pending: 'Waits for its turn.', running: 'The specialist is working on it.', succeeded: 'The task is done. Its result is not here yet.', failed: 'The specialist failed.', blocked: 'Waits for an earlier task.', cancelled: 'It was stopped.' }[t.status]
}

/** The order of PLACE, so the drawing stands before the reports about it. Unknown kinds come last. */
const rank = (type: string) => { const i = Object.keys(PLACE).indexOf(type); return i < 0 ? 99 : i }

/** The latest results of one part of the work. What is not there says why. */
function Section({ id, tab, results, tasks, decided }: { id: string; tab: string; results: Artifact[]; tasks: Task[]; decided: () => Promise<void> }) {
  const mine = results.filter((a) => tabOf(a.type) === tab).sort((a, b) => Number(b.needs_decision) - Number(a.needs_decision) || rank(a.type) - rank(b.type))
  const missing = Object.entries(PLACE).filter(([type, [place]]) => place === tab && !mine.some((a) => a.type === type)).map(([type, [, agent]]) => ({ type, task: tasks.find((t) => t.agent === agent) }))
  const waiting = missing.filter((m) => m.task)
  const left = [...new Set(missing.filter((m) => !m.task).map((m) => (m.type.endsWith('Calculation') ? 'Other calculations' : typeName(m.type))))]
  const planned = tasks.some((t) => t.agent === 'planner' && t.status === 'succeeded') || tasks.some((t) => /^T\d/.test(t.key))
  return (
    <div className="space-y-5">
      {mine.map((a) => (a.type in PLACE || a.type.endsWith('Calculation') ? <ArtifactPanel key={a.id} a={a} decided={decided} /> : (
        <Panel key={(a as Artifact).id} title={typeName((a as Artifact).type)}>
          <div className="space-y-4"><p className="text-dim">There is no special view for this kind of result yet. This is its raw content.</p>
            <pre className="code max-h-[70vh]">{JSON.stringify((a as Artifact).content, null, 2)}</pre><Source a={a} /></div>
        </Panel>
      )))}
      {waiting.length > 0 && (
        <Panel title="Not here yet" action={<a className="link" href={`#/projects/${id}/plan`}>Open the task list</a>}>
          <ul className="divide-y divide-line">
            {waiting.map(({ type, task }) => <li key={type} className="py-2"><div className="flex flex-wrap justify-between gap-x-4"><span className="font-medium">{typeName(type)}</span><TaskBadge status={task!.status} /></div><p className="break-words text-dim">{why(task!)}</p></li>)}
          </ul>
        </Panel>
      )}
      {!tasks.length ? <Empty>No plan yet. Plan this project to get results here.</Empty>
        : !planned ? <Empty>The plan is not written yet, so it is not known which results belong here.</Empty>
          : left.length > 0 && <p className="text-dim">Not in this plan: {left.join(', ')}.</p>}
    </div>
  )
}

/** Every version of every result, newest first. */
export const Versions = ({ id, artifacts, tasks }: { id: string; artifacts: Artifact[]; tasks: Task[] }) => (
  <>
    {!artifacts.length && <Empty>No results yet.</Empty>}
    <ul className="divide-y divide-line">
      {artifacts.map((a) => (
        <li key={a.id} className="py-2">
          <div className="flex flex-wrap justify-between gap-x-4"><ResultLink project={id} a={a} /><span className="text-dim">{tasks.some((t) => t.id === a.task_id) ? 'Latest plan' : 'Earlier plan'}</span></div>
          <Source a={a} />
          {a.needs_decision && <p className="text-warn">Waits for your decision</p>}
          <Decision a={a} />
        </li>
      ))}
    </ul>
  </>
)

function History({ id, artifacts, tasks }: { id: string; artifacts: Artifact[]; tasks: Task[] }) {
  const events = useLoad<LogEvent[]>(`/events?project_id=${id}&limit=200`)
  const stamp = `${artifacts.length} ${tasks.map((t) => t.status).join()}`
  useOnChange(stamp, events.reload)
  return (
    <div className="grid items-start gap-5 xl:grid-cols-2">
      <Panel title="All versions of results"><Versions id={id} artifacts={artifacts} tasks={tasks} /></Panel>
      <Panel title="Events">
        <Problem retry={events.reload}>{events.error}</Problem>
        {events.data ? <EventList events={events.data} /> : !events.error && <Loading what="Loading events" />}
        {events.data?.length === 200 && <p className="mt-2 text-dim">Only the last 200 events are shown.</p>}
      </Panel>
    </div>
  )
}

/** One project. `tab` comes from the address: #/projects/<id>/<tab>. */
export function ProjectWorkspace({ id, tab: asked }: { id: string; tab?: string }) {
  const work = useWork()
  const live = work.projects?.find((p) => p.id === id)
  const project = useLoad<Project>(`/projects/${id}`)
  const ownTasks = useLoad<Task[]>(`/projects/${id}/tasks`) // an archived project is not in the shared work
  const loaded = useLoad<Artifact[]>(`/projects/${id}/artifacts`)
  const agents = useLoad<Agent[]>('/agents').data
  const { busy, error, run } = useAction()
  const form = useAction()
  const [draft, setDraft] = useState<Record<string, string>>({}) // only what you changed, kept while you look at other tabs
  const [asking, ask] = useState(false)
  const [selected, select] = useState<string>()
  const p = project.data, artifacts = loaded.data
  const reloadProject = project.reload, reloadTasks = ownTasks.reload, reloadArtifacts = loaded.reload

  useEffect(() => {
    if (live && p && (live.updated_at !== p.updated_at || live.status !== p.status)) void reloadProject()
    if (live && artifacts && live.results.some((r) => !artifacts.some((a) => a.id === r.id && a.needs_decision === r.needs_decision))) void reloadArtifacts()
  }, [live, !p, !artifacts])
  useEffect(() => {
    if (!live && ownTasks.data?.some((t) => isActive(t.status))) void Promise.all([reloadTasks(), reloadArtifacts()])
  }, [work.projects])

  if (!p) return project.error ? <div className="space-y-3"><Problem retry={project.reload}>{project.error}</Problem><a href="#/projects" className="link">All projects</a></div> : <Loading what="Loading the project" />

  const taskList = live?.tasks ?? ownTasks.data
  const tasks = taskList ?? [], all = artifacts ?? []
  const refresh = async () => { await Promise.all([project.reload(), ownTasks.reload(), loaded.reload(), work.reload()]) }
  const act = async (path: string) => { await call(path, 'POST'); await refresh() }
  const retry = (t: Task) => act(`/tasks/${t.id}/retry`)
  const open = (to: string) => { location.hash = `#/projects/${id}/${to}` }

  // Only the newest result of each kind from the latest plan. Older ones are in the history.
  const results = all.filter((a) => tasks.some((t) => t.id === a.task_id)).filter((a, i, list) => list.findIndex((x) => x.type === a.type) === i)
  const decisions = results.filter((a) => a.needs_decision)
  const hardware = work.hardware.filter((h) => h.project_id === id)
  const failed = tasks.filter((t) => t.status === 'failed'), stopped = tasks.filter((t) => t.status === 'cancelled').length
  const recent = results.filter((a) => !a.needs_decision && a.type !== 'InventionBrief')
  const brief = all.find((a) => a.type === 'InventionBrief')
  const active = tasks.some((t) => isActive(t.status))
  const done = tasks.filter((t) => t.status === 'succeeded').length
  const approved = results.filter((a) => a.decision?.approved)

  const saved: Record<string, string> = { name: p.name, description: p.description, disciplines: p.disciplines.join(', '), status: p.status }
  const input = (name: string) => ({ name, value: draft[name] ?? saved[name], onChange: (e: { target: { value: string } }) => setDraft((d) => ({ ...d, [name]: e.target.value })) })
  // Send only what the user changed, so a plan that finished meanwhile is not undone.
  const changes = Object.entries(draft).filter(([k, v]) => v !== saved[k]).map(([k, v]) => [k, k === 'disciplines' ? v.split(',').map((d) => d.trim()).filter(Boolean) : v])
  const save = form.submit(async () => {
    await call(`/projects/${id}`, 'PATCH', Object.fromEntries(changes))
    await refresh()
    setDraft({})
  })

  const overview = (
    <div className="space-y-5">
      {(decisions.length > 0 || hardware.length > 0 || failed.length > 0 || stopped > 0) && (
        <Panel title="Waits for you">
          <ul className="divide-y divide-line">
            {decisions.map((a) => <li key={a.id} className="py-2"><Badge tone="warn" open>{typeName(a.type)} waits for your decision, below</Badge></li>)}
            {hardware.map((h) => <li key={h.id} className="py-2"><Hardware request={h} /></li>)}
            {failed.map((t) => <li key={t.id} className="py-2"><TaskRow t={t} agents={agents} retry={retry} /></li>)}
            {stopped > 0 && <li className="py-2">{stopped} {stopped === 1 ? 'task was' : 'tasks were'} stopped. <a className="link" href={`#/projects/${id}/plan`}>Open the plan to try again</a></li>}
          </ul>
        </Panel>
      )}
      {decisions.map((a) => <ArtifactPanel key={a.id} a={a} decided={refresh} />)}
      <Panel title="Workflow">
        {!taskList ? !ownTasks.error && <Loading what="Loading tasks" />
          : p.lifecycle_type === 'software' ? <p>This project follows the software lifecycle. <a className="link" href={`#/projects/${id}/sdlc`}>Open its stages</a></p>
          : !tasks.length ? <Empty>Dagsmith reads your description and writes requirements, tasks and risks. To answer its questions later, add the answers to the description and plan again.</Empty>
            : <div className="space-y-3"><p aria-live="polite">{stage(tasks)}</p><WorkflowGraph tasks={tasks} agents={agents} onSelect={(t) => { select(t.id); open('plan') }} /></div>}
      </Panel>
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <div className="min-w-0 space-y-5">
          {brief && <BriefPanel a={brief} old={tasks.length > 0 && !!brief.task_id && !results.includes(brief)} />}
          {recent.length > 0 && (
            <Panel title="Recent results" action={<a className="link" href={`#/projects/${id}/history`}>All versions</a>}>
              <ul className="divide-y divide-line">{recent.slice(0, 6).map((a) => <li key={a.id} className="py-2"><ResultLink project={id} a={a} /><Source a={a} /><Decision a={a} /></li>)}</ul>
            </Panel>
          )}
        </div>
        <Panel title="Project details">
          <p className="mb-3 text-xs text-dim">Kind of work: <span className="text-text">{kindOfProject(p)}</span>. It is fixed when the project is created.</p>
          <form onSubmit={save} className="space-y-3">
            <Field label="Name"><input {...input('name')} required maxLength={120} /></Field>
            <Field label="Description"><textarea {...input('description')} rows={6} maxLength={20000} /></Field>
            <Field label="Engineering disciplines" hint="Separate with commas"><input {...input('disciplines')} /></Field>
            <Field label="Status"><select {...input('status')}>{STATUSES.map((s) => <option key={s} value={s}>{words(s)}</option>)}</select></Field>
            <Problem>{form.error}</Problem>
            <button className="btn-main" disabled={form.busy || !changes.length}>{form.busy ? 'Saving…' : 'Save changes'}</button>
          </form>
          <h3 className="mt-4 font-semibold">Project folder</h3>
          <p className="break-all font-mono text-xs text-dim">{p.folder}</p>
        </Panel>
      </div>
    </div>
  )

  // Without an answer nobody knows if there is a plan, so say nothing about it.
  const known = artifacts && taskList, unknown = loaded.error || ownTasks.error ? null : <Loading />
  const softwareLifecycle = p.lifecycle_type === 'software' || p.lifecycle_type === 'hybrid'
  const tabs = [
    { id: 'overview', label: 'Overview', content: overview },
    ...(softwareLifecycle ? [{ id: 'sdlc', label: 'Software lifecycle', content: <Suspense fallback={<Loading what="Loading software lifecycle" />}><SdlcWorkspace project={p} /></Suspense> }] : []),
    ...(p.lifecycle_type === 'software' ? [] : [{ id: 'plan', label: 'Requirements and plan', content: known ? <PlanTab project={id} tasks={tasks} agents={agents} artifacts={all} selected={selected} select={select} retry={retry} /> : unknown }]),
    ...(p.lifecycle_type === 'software' ? [] : SECTIONS).map(([key, label]) => {
      const count = results.filter((a) => tabOf(a.type) === key).length
      return { id: key, label, note: count > 0 && <span className="text-xs text-dim">{count}<span className="sr-only"> {count === 1 ? 'result' : 'results'}</span></span>, content: known ? <Section id={id} tab={key} results={results} tasks={tasks} decided={refresh} /> : unknown }
    }),
    { id: 'files', label: 'Files', content: <FileViewer projectId={id} /> },
    { id: 'history', label: 'History', content: known ? <History id={id} artifacts={all} tasks={tasks} /> : unknown },
  ]
  const tab = tabs.some((t) => t.id === asked) ? asked! : 'overview'
  const plan = `/projects/${id}/plan`

  return (
    <Page title={p.name} about={<><a href="#/projects" className="link">All projects</a> <span aria-hidden>/</span> {[kindOfProject(p), tasks.length > 0 && `${done} of ${tasks.length} tasks done`, p.disciplines.join(', ')].filter(Boolean).join('. ')}</>} action={<>
      <StatusText status={live?.status ?? p.status} />
      <a className="btn" href={`#/workspace/${id}`}>Open the workspace</a>
      {active
        ? <button type="button" className="btn" disabled={busy} onClick={() => run(() => act(`/projects/${id}/cancel`))}>Stop</button>
        : p.lifecycle_type !== 'software' && <button type="button" className="btn-main" disabled={busy || !taskList || !artifacts} onClick={() => (results.length ? ask(true) : run(() => act(plan)))}>{all.some((a) => a.type === 'EngineeringPlan') ? 'Plan again' : 'Plan this project'}</button>}
    </>}>
      <Problem>{error}</Problem>
      <Problem retry={refresh}>{(live ? undefined : ownTasks.error) ?? loaded.error}</Problem>
      {tab !== 'overview' && (decisions.length > 0 || hardware.length > 0) && (
        <div role="status" className="space-y-1 rounded-md border border-warn/60 bg-warn/10 px-3 py-2">
          {decisions.map((a) => <p key={a.id}><Badge tone="warn" open>{typeName(a.type)} waits for your decision</Badge> <a className="link ml-2" href={`#/projects/${id}/overview`}>Read it and decide</a></p>)}
          {hardware.map((h) => <Hardware key={h.id} request={h} />)}
        </div>
      )}
      <div className="rounded-md border border-line bg-panel/60 p-1">
        <Tabs label="Parts of this project" tabs={tabs} value={tab} onChange={open} />
      </div>
      {asking && (
        <Confirm title="Replace the current plan?" yes="Replace the plan" danger onNo={() => ask(false)} onYes={() => { ask(false); void run(() => act(plan)) }}>
          <p>A new plan starts from your description. The current plan with its {tasks.length} tasks is no longer used. Its results stay in the history.</p>
          {decisions.map((a) => <p key={a.id} className="mt-2 text-warn">{typeName(a.type)} version {a.version} waits for your decision. It is dropped, and you can no longer approve it.</p>)}
          {approved.map((a) => <p key={a.id} className="mt-2 text-warn">Your approval of {typeName(a.type).toLowerCase()} version {a.version} does not count for the new plan.</p>)}
          {hardware.length > 0 && <p className="mt-2 text-warn">The open hardware request will no longer be valid.</p>}
          {changes.length > 0 && <p className="mt-2 text-warn">Your changes in the project details are not saved, so the new plan will not use them.</p>}
        </Confirm>
      )}
    </Page>
  )
}
