import { useState } from 'react'
import { call, type Agent, type Artifact, type Brief, type Failure, type Plan, type Task } from '../api'
import { WorkflowGraph } from '../components/WorkflowGraph'
import { Badge, Empty, Field, List, Panel, Problem, TaskBadge, useAction, when } from '../ui'
import { useWork } from '../work'
import { Source } from './Results'

/** Where each kind of result is shown, and which specialist makes it. */
export const PLACE: Record<Artifact['type'], [tab: string, agent: string]> = {
  InventionBrief: ['plan', 'intent_engine'], EngineeringPlan: ['plan', 'planner'],
  ResearchReport: ['research', 'scientific_research'],
  CircuitDesign: ['design', 'electronics_engineer'], ConceptReport: ['design', 'invention_architect'], SystemsReport: ['design', 'systems_engineer'], ProcurementList: ['design', 'procurement'],
  ElectricalCalculation: ['design', 'electrical_engineer'], MechanicalCalculation: ['design', 'mechanical_engineer'], RoboticsCalculation: ['design', 'robotics_engineer'],
  VisionCalculation: ['design', 'vision_engineer'], CivilCalculation: ['design', 'civil_engineer'], ChemicalCalculation: ['design', 'chemical_engineer'],
  VehicleCalculation: ['design', 'vehicle_engineer'], EnergyCalculation: ['design', 'energy_engineer'],
  FirmwarePackage: ['build', 'embedded_engineer'], SoftwarePackage: ['build', 'software_engineer'],
  SimulationReport: ['simulation', 'simulation_engineer'],
  TestReport: ['testing', 'test_engineer'], DiagnosisReport: ['testing', 'debugging_engineer'],
  AuditReport: ['audit', 'independent_auditor'], DocumentSet: ['documents', 'documentation_engineer'],
}
/** A kind this page does not know yet still gets a place. */
export const tabOf = (type: string) => (PLACE as Record<string, [string, string]>)[type]?.[0] ?? (type.endsWith('Calculation') ? 'design' : 'documents')

const EarlierPlan = () => <p className="text-warn">This is from an earlier plan. The latest plan has not written its own yet.</p>

export const BriefPanel = ({ a, old }: { a: Artifact & { content: Brief }; old: boolean }) => (
  <Panel title="What Dagsmith understood">
    <div className="space-y-4">
      {old && <EarlierPlan />}
      <p>{a.content.goal}</p>
      <List title="Safety points to respect" tone="text-warn" items={a.content.safety} />
      <List title="Questions for you" items={a.content.open_questions} />
      <List title="What Dagsmith assumed" items={a.content.assumptions} />
      <List title="Limits you gave" items={a.content.constraints} />
      <Source a={a} />
    </div>
  </Panel>
)

const PlanPanel = ({ a, old }: { a: Artifact & { content: Plan }; old: boolean }) => (
  <Panel title="Requirements and risks">
    <div className="space-y-4">
      {old && <EarlierPlan />}
      <p>{a.content.summary}</p>
      <p className="text-dim">Complexity: {a.content.complexity}. Parts of the system: {a.content.subsystems.join(', ')}.</p>
      <List title="Requirements" items={a.content.requirements.map((r) => <><b>{r.id}</b> {r.text} <span className="text-dim">Check: {r.acceptance}</span></>)} />
      <List title="Risks" items={a.content.risks.map((r) => <>{r.risk} <span className="text-dim">Plan: {r.mitigation}</span></>)} />
      <List title="Nobody at Dagsmith does this yet" tone="text-warn" items={a.content.not_covered ?? []} />
      <Source a={a} />
    </div>
  </Panel>
)

const NOTE: Partial<Record<Task['status'], string>> = { failed: 'text-bad', blocked: 'text-warn' }

/** Asks why first: the reason goes to the agent. Everything that used the old result is made again too. */
function Redo({ t }: { t: Task }) {
  const { reload } = useWork()
  const { busy, error, run } = useAction()
  const [open, setOpen] = useState(false)
  const [why, setWhy] = useState('')
  if (!open) return <button type="button" className="btn" onClick={() => setOpen(true)}>Do it again</button>
  return (
    <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); void run(async () => { await call(`/tasks/${t.id}/redo`, 'POST', { reason: why.trim() }); setOpen(false); setWhy(''); await reload() }) }}>
      <Field label="What should be different?" hint="Work that used this result is done again too. A new circuit needs your approval again. Old versions stay.">
        <textarea rows={2} maxLength={2000} value={why} onChange={(e) => setWhy(e.target.value)} />
      </Field>
      <Problem>{error}</Problem>
      <div className="flex gap-2"><button className="btn-main" disabled={busy || !why.trim()}>{busy ? 'Asking…' : 'Do it again'}</button><button type="button" className="btn-quiet" onClick={() => setOpen(false)}>Cancel</button></div>
    </form>
  )
}

/** What kind of trouble it is, what helps, and when Dagsmith tries again by itself. */
function Trouble({ f }: { f: Failure }) {
  return (
    <div className="space-y-1 rounded-md border border-line bg-ink/40 p-2 text-xs">
      <p className="flex flex-wrap items-center gap-2"><Badge tone={f.passing || f.kind === 'approval_required' ? 'warn' : 'bad'} open={f.passing}>{f.name}</Badge>{f.again_at && <span className="text-warn">Tries again by itself at {new Date(f.again_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>}</p>
      <p><span className="text-dim">What to do:</span> {f.advice}.{f.build && ` ${f.build.otherwise}.`}</p>
      {!!f.upstream?.length && <p><span className="text-dim">Look first at:</span> {f.upstream.join(', ')}</p>}
    </div>
  )
}

export function TaskRow({ t, agents, retry }: { t: Task; agents?: Agent[]; retry: (t: Task) => Promise<void> }) {
  const { busy, error, run } = useAction()
  const needs = t.needs.filter((n) => n !== 'plan' && n !== 'intent')
  return (
    <div className="space-y-1 rounded-md border border-line/70 bg-ink/25 p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <p className="min-w-0 break-words font-medium">{/^T\d/.test(t.key) && <span className="text-dim">{t.key} </span>}{t.title}</p>
        <TaskBadge status={t.status} />
      </div>
      <p className="text-dim">{agents?.find((a) => a.id === t.agent)?.name ?? t.agent}{needs.length > 0 && `, after ${needs.join(', ')}`}</p>
      {t.description && <p className="break-words">{t.description}</p>}
      {t.acceptance && <p className="break-words text-dim">Done when: {t.acceptance} <span className="text-warn">Not checked automatically.</span></p>}
      {t.note && <p className={`break-words ${NOTE[t.status] ?? 'text-dim'}`}>{t.note}</p>}
      {t.failure && t.status !== 'succeeded' && t.status !== 'running' && t.status !== 'cancelled' && <Trouble f={t.failure} />}
      <Problem>{error}</Problem>
      {(t.status === 'failed' || t.status === 'cancelled') && <button type="button" className="btn" disabled={busy} onClick={() => run(() => retry(t))}>Try again</button>}
      {t.status === 'succeeded' && /^T\d/.test(t.key) && <Redo t={t} />}
    </div>
  )
}

/** One task in full, with when it ran and what it made. */
export const TaskDetails = ({ t, agents, retry, result }: { t: Task; agents?: Agent[]; retry: (t: Task) => Promise<void>; result?: string }) => (
  <div className="space-y-1">
    <TaskRow key={t.id} t={t} agents={agents} retry={retry} />
    <p className="text-dim">
      {t.started_at ? `Started ${when(t.started_at)}. ` : 'Not started. '}{t.finished_at && `Ended ${when(t.finished_at)}. `}{t.attempts > 0 && `Tried ${t.attempts === 1 ? 'once' : `${t.attempts} times`}. `}
      {result && <a className="link" href={result}>Open its result</a>}
    </p>
  </div>
)

export function PlanTab({ project, tasks, agents, artifacts, selected, select, retry }: {
  project: string; tasks: Task[]; agents?: Agent[]; artifacts: Artifact[]; selected?: string; select: (id?: string) => void; retry: (t: Task) => Promise<void>
}) {
  const brief = artifacts.find((a) => a.type === 'InventionBrief'), plan = artifacts.find((a) => a.type === 'EngineeringPlan')
  const old = (a: Artifact) => tasks.length > 0 && !!a.task_id && !tasks.some((t) => t.id === a.task_id)
  const chosen = tasks.find((t) => t.id === selected)
  const result = chosen && artifacts.find((a) => a.task_id === chosen.id)
  const completed = tasks.filter((t) => t.status === 'succeeded').length
  const running = tasks.filter((t) => t.status === 'running').length
  const blocked = tasks.filter((t) => t.status === 'failed' || t.status === 'blocked').length
  if (!tasks.length && !brief && !plan) return <Empty>No plan yet. Dagsmith reads your description and writes requirements, tasks and risks.</Empty>
  return (
    <div className="space-y-5">
      {tasks.length > 0 && (
        <Panel title="Workflow" action={<span className="text-xs text-dim">{completed} of {tasks.length} done{running ? ` · ${running} running` : ''}{blocked ? ` · ${blocked} need attention` : ''}</span>}>
          <WorkflowGraph tasks={tasks} agents={agents} selected={selected} onSelect={(t) => select(t.id === selected ? undefined : t.id)} />
          <div aria-live="polite">
            {chosen && (
              <section aria-label="Details of the chosen task" className="mt-3 rounded-md border border-line bg-raised p-3">
                <TaskDetails t={chosen} agents={agents} retry={retry} result={result && `#/workspace/${project}/${result.id}`} />
              </section>
            )}
          </div>
        </Panel>
      )}
      <div className="grid items-start gap-5 xl:grid-cols-2">
        {tasks.length > 0 && (
          <Panel title={`Tasks · ${tasks.length}`}>
            <ul className="divide-y divide-line">{tasks.map((t) => <li key={t.id} className="py-3"><TaskRow t={t} agents={agents} retry={retry} /></li>)}</ul>
          </Panel>
        )}
        <div className="min-w-0 space-y-5">
          {brief && <BriefPanel a={brief} old={old(brief)} />}
          {plan && <PlanPanel a={plan} old={old(plan)} />}
        </div>
      </div>
    </div>
  )
}
