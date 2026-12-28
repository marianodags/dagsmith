import { useState, type ReactNode } from 'react'
import { call, type Artifact, type Audit, type Check, type Circuit, type Firmware, type Research, type Task, type Tests } from '../api'
import { ConceptView, DocumentsView, SoftwareView, SystemsView } from './DesignViews'
import { CalculationView, DiagnosisView, ProcurementView } from './DisciplineViews'
import { SimulationView } from './SimulationViews'
import { Field, List, Panel, Problem, useAction, when, words } from '../ui'

// How far each result was really checked, in words that promise no more than that.
const PROOF: Record<string, string> = {
  proposed: 'This is a proposal, nothing in it has been tested.',
  sources_checked: "Every number was found in the maker's own document.",
  partly_confirmed: 'Some numbers were not found in a document. Check them yourself.',
  static_checked: 'Checked by design rules on paper. Not simulated, not built.',
  compiled: 'It compiled. It has never run on a board.',
  logic_tested: 'The decision logic passed on this computer. The real hardware is not tested.',
  audited_on_paper: 'Checked on paper. Nothing is physically verified.',
  traced_on_paper: 'Traced on paper. The links are a model opinion. Nothing was built.',
  assembled: 'Put together from the other results. It adds no proof of its own.',
  logic_simulated: 'The firmware logic ran against invented soil. The circuit was not simulated.',
  simulated: 'The firmware logic ran against invented soil, and the pump switch ran in ngspice with generic parts. Nothing real was tested.',
  calculated: 'Calculated with textbook formulas on paper. Not a certification, nothing was tested.',
  diagnosed: 'Likely causes, not proven. The next measurement decides.',
  problems_found: 'The auditor found problems. Do not build this yet.',
}

export const Source = ({ a }: { a: Artifact }) => (
  <p className="text-dim">Version {a.version}, {when(a.created_at)}, written by {a.model}. {PROOF[a.state] ?? words(a.state)}</p>
)

const MISSING = 'Possibly missing, in the AI model\'s opinion. Compare with the parts list'

const MARK: Record<Check['result'], [string, string]> = { pass: ['OK', 'text-good'], warn: ['Look', 'text-warn'], fail: ['Problem', 'text-bad'] }
const RANK = { fail: 0, warn: 1, pass: 2 }

const Checks = ({ checks }: { checks: Check[] }) => (
  <div>
    <h3 className="font-semibold">Checks</h3>
    <ul className="mt-1 divide-y divide-line">
      {[...checks].sort((a, b) => RANK[a.result] - RANK[b.result]).map((c) => (
        <li key={c.name} className="flex gap-3 py-1.5">
          <span className={`w-16 shrink-0 font-medium ${MARK[c.result][1]}`}>{MARK[c.result][0]}</span>
          <span className="min-w-0 break-words">{c.name}. <span className="text-dim">{c.detail}</span></span>
        </li>
      ))}
    </ul>
  </div>
)

function ResearchView({ r }: { r: Research }) {
  return (
    <div className="space-y-4">
      {r.parts.map((p) => (
        <List key={p.id} title={p.name} items={[
          ...(p.note ? [<b key="note">{p.note}</b>] : []),
          ...Object.values(p.facts).map((f) => (
            <>{f.meaning}. {f.confirmed
              ? <a href={f.source} target="_blank" rel="noreferrer" title={f.quote} className="text-accent hover:underline">Source{f.page ? `, page ${f.page}` : ''}</a>
              : <b className="text-warn">Not confirmed</b>}</>
          )),
        ]} />
      ))}
      <List title={MISSING} tone="text-warn" items={r.not_covered} />
      <List title="Documents that could not be read" tone="text-warn" items={r.sources.filter((s) => s.error).map((s) => `${s.url}: ${s.error}`)} />
    </div>
  )
}

const CircuitView = ({ c }: { c: Circuit }) => (
  <div className="space-y-4">
    <List title="Warnings" tone="text-warn" items={c.warnings} />
    <List title={MISSING} tone="text-warn" items={c.not_covered} />
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="overflow-x-auto">
        <table className="w-full text-left">
          <caption className="text-left font-semibold">Wiring</caption>
          <thead className="text-dim"><tr><th className="py-1 pr-4 font-medium">Wire</th><th className="py-1 font-medium">Join these pins</th></tr></thead>
          <tbody>{c.wiring.map((w) => <tr key={w.net} className="border-t border-line align-top"><th scope="row" className="py-1.5 pr-4 font-mono font-normal">{w.net}</th><td className="py-1.5">{w.joins.join(', ')}</td></tr>)}</tbody>
        </table>
      </div>
      <List title="Parts" items={c.components.map((p) => <><b>{p.ref}</b> {p.name}</>)} />
    </div>
    <Checks checks={c.checks} />
  </div>
)

const share = (x: [number, number] | null) => (x ? `${((100 * x[0]) / x[1]).toFixed(1)}%` : 'unknown')

const FirmwareView = ({ f }: { f: Firmware }) => (
  <div className="space-y-4">
    <p>Starts watering at {f.limits.dry_percent}% moisture, stops at {f.limits.wet_percent}%. The pump runs {f.limits.max_run_seconds} seconds at most, then rests {f.limits.rest_minutes} minutes.</p>
    <p className="text-dim">Why: {f.limits.why}</p>
    <List title="Before first use" items={f.notes} />
    <List title="Build" items={[
      `${f.build.tool} compiled it for ${f.board} in ${f.build.seconds} seconds`,
      `Memory ${share(f.build.ram)}, flash ${share(f.build.flash)}`,
      <>File <span className="break-all font-mono">{f.build.binary}</span></>,
    ]} />
  </div>
)

const TestsView = ({ t }: { t: Tests }) => (
  <div className="space-y-4">
    <List title={`Logic tests on this computer: ${t.logic_tests.filter((x) => x.passed).length} of ${t.logic_tests.length} passed`} items={t.logic_tests.map((x) => x.name)} />
    <List title="Not tested" tone="text-warn" items={t.not_tested} />
    <List title="Tests for you to do on the real thing" items={t.bench_tests.map((b) => <>{b.do}. <span className="text-dim">Expect: {b.expect}. {words(b.result)}.</span></>)} />
  </div>
)

const VERDICT: Record<string, [string, string]> = {
  covered: ['Covered on paper', 'text-good'], partly: ['Partly', 'text-warn'], not_covered: ['Not covered', 'text-bad'],
  needs_physical_test: ['Needs a real test', 'text-warn'], not_reviewed: ['Not reviewed', 'text-dim'],
}

const AuditView = ({ a }: { a: Audit }) => (
  <div className="space-y-4">
    <p className="font-medium">{a.conclusion}</p>
    <Checks checks={a.checks} />
    <List title="Requirements, in the AI model's opinion" items={a.requirements.map((r) => {
      const [label, tone] = VERDICT[r.verdict] ?? [r.verdict, '']
      return <><b>{r.id}</b> {r.text} <span className={`font-medium ${tone}`}>{label}.</span> <span className="text-dim">{r.reason}</span></>
    })} />
    <List title="Concerns, in the AI model's opinion" items={a.concerns} />
  </div>
)

function Approval({ a, decided }: { a: Artifact; decided: () => Promise<void> }) {
  const { busy, error, run } = useAction()
  const [reason, setReason] = useState('')
  // Plain buttons, not a form: pressing Enter in the note must never approve anything.
  const send = (approve: boolean) => run(async () => { await call(`/artifacts/${a.id}/decision`, 'POST', { approve, reason }); await decided() })
  if (a.decision) return <p className={a.decision.approved ? 'text-good' : 'text-bad'}>You {a.decision.approved ? 'approved' : 'rejected'} this, {when(a.decision.at)}. {a.decision.reason}</p>
  if (!a.needs_decision) return null
  return (
    <div className="space-y-3 rounded border border-warn/60 bg-warn/10 p-4">
      <p className="font-semibold">Your decision is needed</p>
      <p>Read the warnings, the wiring and the checks. Dagsmith writes no firmware until you approve. Approving does not power or build anything.</p>
      <Field label="Note (optional)"><input value={reason} maxLength={2000} onChange={(e) => setReason(e.target.value)} /></Field>
      <Problem>{error}</Problem>
      <div className="flex flex-wrap gap-3">
        <button type="button" className="btn-main" disabled={busy} onClick={() => send(true)}>Approve this circuit</button>
        <button type="button" className="btn" disabled={busy} onClick={() => send(false)}>Reject</button>
      </div>
      <p className="text-dim">To change the circuit, reject it, change the project description, then plan again.</p>
    </div>
  )
}

function view(a: Artifact): [string, ReactNode] | null {
  switch (a.type) {
    case 'ResearchReport': return ['Parts and sources', <ResearchView r={a.content} />]
    case 'CircuitDesign': return ['Circuit', <CircuitView c={a.content} />]
    case 'FirmwarePackage': return ['Firmware', <FirmwareView f={a.content} />]
    case 'TestReport': return ['Tests', <TestsView t={a.content} />]
    case 'AuditReport': return ['Audit', <AuditView a={a.content} />]
    case 'ConceptReport': return ['Concepts', <ConceptView c={a.content} />]
    case 'SystemsReport': return ['Traceability and power', <SystemsView c={a.content} />]
    case 'SoftwarePackage': return ['PC program', <SoftwareView c={a.content} />]
    case 'SimulationReport': return ['Simulation', <SimulationView c={a.content} />]
    case 'DocumentSet': return ['Documents', <DocumentsView c={a.content} />]
    case 'ProcurementList': return ['Shopping list', <ProcurementView c={a.content} />]
    case 'DiagnosisReport': return ['Diagnosis', <DiagnosisView c={a.content} />]
    case 'InventionBrief':
    case 'EngineeringPlan': return null
    default: return [a.type.replace('Calculation', ' calculations'), <CalculationView c={a.content} />]
  }
}

const ORDER = ['CircuitDesign', 'AuditReport', 'DiagnosisReport', 'SystemsReport', 'SimulationReport', 'TestReport', 'FirmwarePackage', 'SoftwarePackage', 'ResearchReport',
  'ProcurementList', 'ConceptReport', 'ElectricalCalculation', 'MechanicalCalculation', 'RoboticsCalculation', 'VisionCalculation', 'CivilCalculation',
  'ChemicalCalculation', 'VehicleCalculation', 'EnergyCalculation', 'DocumentSet']

/** Only results of the latest plan. Older ones stay in the project folder's history. */
export function Results({ artifacts, tasks, decided }: { artifacts: Artifact[]; tasks: Task[]; decided: () => Promise<void> }) {
  const current = new Set(tasks.map((t) => t.id))
  const newest = ORDER.flatMap((type) => artifacts.find((a) => a.type === type && current.has(a.task_id)) ?? [])
  return newest.map((a) => {
    const [title, body] = view(a)!
    return (
      <Panel key={a.id} title={title}>
        <div className="space-y-4"><Approval a={a} decided={decided} />{body}<Source a={a} /></div>
      </Panel>
    )
  })
}
