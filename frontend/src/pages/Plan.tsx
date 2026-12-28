import type { Agent, Artifact, Brief, Plan, Task } from '../api'
import { WorkflowGraph } from '../components/WorkflowGraph'
import { Empty, List, Panel, Problem, TaskBadge, useAction, when } from '../ui'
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

export function TaskRow({ t, agents, retry }: { t: Task; agents?: Agent[]; retry: (t: Task) => Promise<void> }) {
  const { busy, error, run } = useAction()
  const needs = t.needs.filter((n) => n !== 'plan' && n !== 'intent')
  return (
    <div className="space-y-1">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <p className="min-w-0 break-words font-medium">{/^T\d/.test(t.key) && <span className="text-dim">{t.key} </span>}{t.title}</p>
        <TaskBadge status={t.status} />
      </div>
      <p className="text-dim">{agents?.find((a) => a.id === t.agent)?.name ?? t.agent}{needs.length > 0 && `, after ${needs.join(', ')}`}</p>
      {t.description && <p className="break-words">{t.description}</p>}
      {t.acceptance && <p className="break-words text-dim">Done when: {t.acceptance}</p>}
      {t.note && <p className={`break-words ${NOTE[t.status] ?? 'text-dim'}`}>{t.note}</p>}
      <Problem>{error}</Problem>
      {(t.status === 'failed' || t.status === 'cancelled') && <button type="button" className="btn" disabled={busy} onClick={() => run(() => retry(t))}>Try again</button>}
    </div>
  )
}

export function PlanTab({ project, tasks, agents, artifacts, selected, select, retry }: {
  project: string; tasks: Task[]; agents?: Agent[]; artifacts: Artifact[]; selected?: string; select: (id?: string) => void; retry: (t: Task) => Promise<void>
}) {
  const brief = artifacts.find((a) => a.type === 'InventionBrief'), plan = artifacts.find((a) => a.type === 'EngineeringPlan')
  const old = (a: Artifact) => tasks.length > 0 && !!a.task_id && !tasks.some((t) => t.id === a.task_id)
  const chosen = tasks.find((t) => t.id === selected)
  const result = chosen && artifacts.find((a) => a.task_id === chosen.id)
  if (!tasks.length && !brief && !plan) return <Empty>No plan yet. Dagsmith reads your description and writes requirements, tasks and risks.</Empty>
  return (
    <div className="space-y-5">
      {tasks.length > 0 && (
        <Panel title="Workflow" action={<span className="text-dim">Choose a task to see its details</span>}>
          <WorkflowGraph tasks={tasks} agents={agents} selected={selected} onSelect={(t) => select(t.id === selected ? undefined : t.id)} />
          <div aria-live="polite">
            {chosen && (
              <section aria-label="Details of the chosen task" className="mt-3 space-y-1 rounded-md border border-line bg-raised p-3">
                <TaskRow key={chosen.id} t={chosen} agents={agents} retry={retry} />
                <p className="text-dim">
                  {chosen.started_at ? `Started ${when(chosen.started_at)}. ` : 'Not started. '}{chosen.finished_at && `Ended ${when(chosen.finished_at)}. `}{chosen.attempts > 1 && `Tried ${chosen.attempts} times. `}
                  {result && <a className="link" href={`#/workspace/${project}/${result.id}`}>Open its result</a>}
                </p>
              </section>
            )}
          </div>
        </Panel>
      )}
      <div className="grid items-start gap-5 xl:grid-cols-2">
        {tasks.length > 0 && (
          <Panel title="Tasks">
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
