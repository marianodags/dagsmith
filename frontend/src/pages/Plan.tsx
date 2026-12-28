import { useEffect } from 'react'
import { call, useLoad, type Agent, type Artifact, type Brief, type Plan, type Task, type TaskStatus } from '../api'
import { List, Panel, Problem, useAction } from '../ui'
import { Results, Source } from './Results'

const STATE: Record<TaskStatus, [string, string]> = {
  pending: ['Waiting', 'text-dim'], running: ['Working…', 'text-accent'], succeeded: ['Done', 'text-good'],
  failed: ['Failed', 'text-bad'], blocked: ['Blocked', 'text-warn'], cancelled: ['Stopped', 'text-dim'],
}

const BriefView = ({ b }: { b: Brief }) => (
  <div className="space-y-4">
    <p>{b.goal}</p>
    <List title="Safety points to respect" tone="text-warn" items={b.safety} />
    <List title="Questions for you" items={b.open_questions} />
    <List title="What Dagsmith assumed" items={b.assumptions} />
    <List title="Limits you gave" items={b.constraints} />
  </div>
)

const PlanView = ({ p }: { p: Plan }) => (
  <div className="space-y-4">
    <p>{p.summary}</p>
    <p className="text-dim">Complexity: {p.complexity}. Parts of the system: {p.subsystems.join(', ')}.</p>
    <List title="Requirements" items={p.requirements.map((r) => <><b>{r.id}</b> {r.text} <span className="text-dim">Check: {r.acceptance}</span></>)} />
    <List title="Risks" items={p.risks.map((r) => <>{r.risk} <span className="text-dim">Plan: {r.mitigation}</span></>)} />
    <List title="Nobody at Dagsmith does this yet" tone="text-warn" items={p.not_covered ?? []} />
  </div>
)

function TaskRow({ t, agent, retry, busy }: { t: Task; agent?: Agent; retry: () => void; busy: boolean }) {
  const [label, tone] = STATE[t.status]
  const needs = t.needs.filter((n) => n !== 'plan' && n !== 'intent')
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <p className="min-w-0 break-words font-medium">{/^T\d/.test(t.key) && <span className="text-dim">{t.key} </span>}{t.title}</p>
        <span className={`font-medium ${tone}`}>{label}</span>
      </div>
      <p className="text-dim">{agent?.name ?? t.agent}{needs.length > 0 && `, after ${needs.join(', ')}`}</p>
      {t.description && <p className="mt-1">{t.description}</p>}
      {t.acceptance && <p className="text-dim">Done when: {t.acceptance}</p>}
      {t.note && <p className={`mt-1 break-words ${tone}`}>{t.note}</p>}
      {(t.status === 'failed' || t.status === 'cancelled') && <button className="btn mt-2" disabled={busy} onClick={retry}>Try again</button>}
    </li>
  )
}

export function PlanSection({ id, changed }: { id: string; changed: () => void }) {
  const tasks = useLoad<Task[]>(`/projects/${id}/tasks`)
  const artifacts = useLoad<Artifact[]>(`/projects/${id}/artifacts`)
  const agents = useLoad<Agent[]>('/agents')
  const { busy, error, run } = useAction()
  const active = tasks.data?.some((t) => t.status === 'pending' || t.status === 'running')
  const reloadTasks = tasks.reload
  const reloadArtifacts = artifacts.reload

  useEffect(() => {
    if (!active) return
    const timer = setInterval(reloadTasks, 2000)
    // Leaving the active state means something finished: fetch the results.
    return () => { clearInterval(timer); void reloadArtifacts(); changed() }
  }, [active])

  const done = tasks.data?.filter((t) => t.status === 'succeeded').length
  useEffect(() => { if (done) void reloadArtifacts() }, [done, reloadArtifacts])

  const act = (path: string) => run(async () => { await call(path, 'POST'); await reloadTasks() })
  const latest = <T extends Artifact['type']>(type: T) => artifacts.data?.find((a): a is Extract<Artifact, { type: T }> => a.type === type)
  const brief = latest('InventionBrief')
  const plan = latest('EngineeringPlan')

  return (
    <div className="space-y-6">
      <Panel title="Engineering plan" action={active
        ? <button className="btn" disabled={busy} onClick={() => act(`/projects/${id}/cancel`)}>Stop</button>
        : <button className="btn-main" disabled={busy || !tasks.data} onClick={() => act(`/projects/${id}/plan`)}>{plan ? 'Plan again' : 'Plan this project'}</button>}>
        <Problem>{error ?? tasks.error ?? artifacts.error}</Problem>
        {!tasks.data?.length && <p className="text-dim">Dagsmith reads your description and writes requirements, tasks and risks. To answer its questions later, add the answers to the description and plan again.</p>}
        <ul className="divide-y divide-line" aria-live="polite">
          {tasks.data?.map((t) => <TaskRow key={t.id} t={t} agent={agents.data?.find((a) => a.id === t.agent)} busy={busy} retry={() => act(`/tasks/${t.id}/retry`)} />)}
        </ul>
      </Panel>
      {(brief || plan) && (
        <div className="grid items-start gap-6 lg:grid-cols-2">
          {brief && <Panel title="What Dagsmith understood"><div className="space-y-4"><BriefView b={brief.content} /><Source a={brief} /></div></Panel>}
          {plan && <Panel title="Requirements and risks"><div className="space-y-4"><PlanView p={plan.content} /><Source a={plan} /></div></Panel>}
        </div>
      )}
      <Results artifacts={artifacts.data ?? []} tasks={tasks.data ?? []} decided={async () => { await Promise.all([reloadTasks(), reloadArtifacts()]); changed() }} />
    </div>
  )
}

export function Agents() {
  const { data, error } = useLoad<Agent[]>('/agents')
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Agents</h1>
      <Problem>{error}</Problem>
      {[true, false].map((ready) => (
        <Panel key={String(ready)} title={ready ? 'Ready to work' : 'Planned, not built yet'}>
          <ul className="divide-y divide-line">
            {data?.filter((a) => a.ready === ready).map((a) => (
              <li key={a.id} className="flex justify-between gap-4 py-2"><div><p className="font-medium">{a.name}</p><p className="text-dim">{a.role}</p></div>
                {!ready && <span className="shrink-0 text-dim">Phase {a.phase}</span>}</li>
            ))}
          </ul>
        </Panel>
      ))}
    </div>
  )
}
