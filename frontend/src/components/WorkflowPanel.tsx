import { useState } from 'react'
import { call, type Agent, type ProjectWork, type Task, type TaskStatus } from '../api'
import { Badge, Empty, Facts, Panel, Problem, TASK, TaskBadge, useAction, when } from '../ui'
import { useWork } from '../work'
import { WorkflowGraph } from './WorkflowGraph'

/** How long a task ran, or how long it runs so far. */
export function took(t: Pick<Task, 'started_at' | 'finished_at'>) {
  if (!t.started_at) return ''
  const s = Math.max(0, Math.round(((t.finished_at ? Date.parse(t.finished_at) : Date.now()) - Date.parse(t.started_at)) / 1000))
  return s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`
}

const COUNTED: TaskStatus[] = ['succeeded', 'running', 'pending', 'blocked', 'failed', 'cancelled']

function TaskDetails({ t, project, agents }: { t: Task; project: ProjectWork; agents?: Agent[] }) {
  const { reload } = useWork()
  const { busy, error, run } = useAction()
  const titles = (tasks: Task[]) => tasks.map((x) => x.title).join(', ')
  const again = t.status === 'failed' || t.status === 'cancelled'
  return (
    <div className="min-w-0 space-y-3">
      <div><h3 className="break-words font-semibold">{t.title}</h3><TaskBadge status={t.status} /></div>
      {t.note && <p className="break-words">{t.note}</p>}
      {t.description && <p className="break-words text-dim">{t.description}</p>}
      <Facts rows={[
        ['Agent', agents?.find((a) => a.id === t.agent)?.name ?? t.agent.replaceAll('_', ' ')],
        ['Needs', titles(project.tasks.filter((x) => t.needs.includes(x.key))) || 'Nothing first'],
        ['Hands over to', titles(project.tasks.filter((x) => x.needs.includes(t.key))) || 'Nobody'],
        ['Done when', t.acceptance || 'Not written down'],
        ['Started', t.started_at ? when(t.started_at) : 'Not yet'],
        ...(t.started_at ? [[t.status === 'running' ? 'Runs for' : 'Took', t.finished_at || t.status === 'running' ? took(t) : 'Not known'] as [string, string]] : []),
        ['Attempts', t.attempts],
      ]} />
      <Problem>{error}</Problem>
      <div className="flex flex-wrap items-center gap-3">
        {again && <button type="button" className="btn" disabled={busy} onClick={() => run(async () => { await call(`/tasks/${t.id}/retry`, 'POST'); await reload() })}>Try again</button>}
        <a className="link" href={`#/projects/${project.id}/plan`}>Open the plan</a>
      </div>
    </div>
  )
}

/** The latest plan of one project. Without a choice it follows the project and the task that work now. */
export function WorkflowPanel({ agents }: { agents?: Agent[] }) {
  const { projects } = useWork()
  const [projectId, setProjectId] = useState('')
  const [taskId, setTaskId] = useState('')
  const planned = projects?.filter((p) => p.tasks.length) ?? []
  const first = (status: TaskStatus) => planned.find((p) => p.tasks.some((t) => t.status === status))
  const project = planned.find((p) => p.id === projectId) ?? first('running') ?? first('pending') ?? planned[0]
  if (!projects) return null
  if (!project) return <Panel title="Workflow"><Empty action={<a className="link" href="#/projects">Open your projects</a>}>No project has a plan yet. Open a project and plan it to see who works on what.</Empty></Panel>
  const count = (status: TaskStatus) => project.tasks.filter((t) => t.status === status).length
  const task = project.tasks.find((t) => t.id === taskId) ?? project.tasks.find((t) => t.status === 'running') ?? project.tasks.find((t) => t.status === 'failed') ?? project.tasks[0]
  return (
    <Panel title="Workflow" action={
      <label className="flex items-center gap-2"><span className="label">Project</span>
        <select className="max-w-72 py-1" value={project.id} onChange={(e) => setProjectId(e.target.value)}>{planned.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>}>
      <div className="mb-3 flex flex-wrap gap-x-5 gap-y-1 text-xs">
        <span>{count('succeeded')} of {project.tasks.length} tasks done</span>
        {COUNTED.slice(1).filter((s) => s !== 'cancelled' || count(s)).map((s) => (
          <Badge key={s} tone={count(s) ? TASK[s].tone : 'dim'} open={!count(s)} live={s === 'running' && count(s) > 0}>{s === 'running' ? 'Running' : TASK[s].label} {count(s)}</Badge>
        ))}
      </div>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <WorkflowGraph tasks={project.tasks} agents={agents} selected={task.id} onSelect={(t) => { setProjectId(project.id); setTaskId(t.id) }} />
        <TaskDetails key={task.id} t={task} project={project} agents={agents} />
      </div>
    </Panel>
  )
}
