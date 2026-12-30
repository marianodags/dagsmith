import { lazy, Suspense, useState, type ReactNode } from 'react'
import { call, useLoad, type Artifact, type Audit, type BenchReport, type Brief, type Circuit, type Firmware, type Plan, type Research, type Tests } from '../api'
import { CircuitDiagram, type Picking } from '../components/CircuitDiagram'
import { Checks, Proof, PROOF } from '../components/Proof'
import { Copyable, FoldedList, Table } from '../components/Table'
import { ConceptView, DocumentsView, SoftwareView, SystemsView } from './DesignViews'
import { CalculationView, DiagnosisView, ProcurementView } from './DisciplineViews'
import { Quote } from './Knowledge'
import { AuditJudged } from './AuditViews'
import { SimulationView, SorterSimulationView } from './SimulationViews'
import { Badge, Facts, Field, List, Loading, Panel, Problem, typeName, useAction, when, words, type Tone } from '../ui'

export const Source = ({ a }: { a: Artifact }) => (
  <p className="text-dim">Version {a.version}, {when(a.created_at)}, written by {a.model}. {PROOF[a.state] ?? words(a.state)}</p>
)

const MISSING = 'Possibly missing, in the AI model\'s opinion. Compare with the parts list'

const Id = ({ children }: { children: ReactNode }) => <span className="whitespace-nowrap font-mono text-xs">{children}</span>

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
    <Table caption="Requirements" head={['ID', 'Requirement', 'Accepted when']} rows={p.requirements.map((r) => [<Id>{r.id}</Id>, r.text, <span className="text-dim">{r.acceptance}</span>])} />
    {p.risks.length > 0 && <Table caption="Risks, in the AI model's opinion" head={['Risk', 'What to do']} rows={p.risks.map((r) => [<span className="font-normal">{r.risk}</span>, r.mitigation])} />}
    <List title="Nobody at Dagsmith does this yet" tone="text-warn" items={p.not_covered ?? []} />
  </div>
)

const ResearchView = ({ r }: { r: Research }) => (
  <div className="space-y-4">
    {r.parts.map((p) => (
      <div key={p.id} className="space-y-1">
        <Table caption={p.name} head={['Fact', 'Source', 'Line in the document']} rows={Object.values(p.facts).map((f) => [
          <span className="font-normal">{f.meaning}</span>,
          f.confirmed ? <a href={f.source} target="_blank" rel="noreferrer" className="link whitespace-nowrap">Source{f.page ? `, page ${f.page}` : ''}</a> : <Badge tone="warn" open>Not confirmed</Badge>,
          <span className="break-words text-xs text-dim">{f.quote}</span>,
        ])} />
        {p.note && <p><b>{p.note}</b></p>}
      </div>
    ))}
    <List title={MISSING} tone="text-warn" items={r.not_covered} />
    <List title="Documents that could not be read" tone="text-warn" items={r.sources.filter((s) => s.error).map((s) => `${s.url}: ${s.error}`)} />
  </div>
)

/** `part` names the research entry of a part. It is empty when any maker will do, and older results do not have it. */
const source = (c: Circuit['components'][number] & { part?: string }) => (c.part === undefined ? 'Not recorded' : c.part ? 'Maker page in "Parts and sources"' : 'Any maker')

// three.js is big, so it loads only with a circuit. If that fails, for example after a new build, the diagram is still there.
const CircuitHologram = lazy(() => import('../components/hologram/CircuitHologram').then((m) => ({ default: m.CircuitHologram }))
  .catch(() => ({ default: () => <p className="text-dim">The 3D view did not load. The diagram and the wiring table below show the same connections.</p> })))

/** Both pictures share one choice. `shared` lets the page around them know it too. */
function CircuitView({ c, shared }: { c: Circuit; shared?: Picking }) {
  const [picked, pick] = useState('')
  const choice = shared ?? { picked, pick }
  return (
    <div className="space-y-5">
      <Suspense fallback={<Loading what="Loading the 3D view" />}><CircuitHologram circuit={c} {...choice} /></Suspense>
      <List title="Warnings" tone="text-warn" items={c.warnings} />
      <List title={MISSING} tone="text-warn" items={c.not_covered} />
      <CircuitDiagram circuit={c} {...choice} />
      <div className="grid items-start gap-5 @4xl:grid-cols-2">
        <Table caption="Wiring" head={['Wire', 'Join these pins']} rows={c.wiring.map((w) => [<Id>{w.net}</Id>, <span className="font-mono text-xs">{w.joins.join(', ')}</span>])} />
        <Table caption="Parts" head={['Reference', 'Part', 'Source']} rows={c.components.map((p) => [<Id>{p.ref}</Id>, p.name, <span className="text-dim">{source(p)}</span>])} />
      </div>
      <Checks checks={c.checks} />
    </div>
  )
}

const share = (x: [number, number] | null) => (x ? `${((100 * x[0]) / x[1]).toFixed(1)}%, ${x[0].toLocaleString()} of ${x[1].toLocaleString()} bytes` : 'unknown')

const SorterRules = ({ f }: { f: Extract<Firmware, { family: 'microfactory' }> }) => (
  <>
    <p>Version {f.firmware_version}, protocol {f.protocol}. The belt runs at {f.limits.belt_speed_mm_s} mm a second. It stops when the PC is silent for {f.limits.host_silence_ms / 1000} s, or after {f.limits.questions_to_the_camera} questions to the camera without an answer. An object goes to the unknown bin when the camera is less than {f.limits.sure_percent}% sure.</p>
    <p className="text-dim">{f.limits.why}.</p>
  </>
)

const FirmwareView = ({ f }: { f: Firmware }) => (
  <div className="space-y-4">
    {f.family ? <SorterRules f={f} /> : <><p>Starts watering at {f.limits.dry_percent}% moisture, stops at {f.limits.wet_percent}%. The pump runs {f.limits.max_run_seconds} seconds at most, then rests {f.limits.rest_minutes} minutes.{f.limits.max_daily_seconds && ` It locks after ${f.limits.max_daily_seconds} seconds of pumping in 24 hours.`}</p>
    <p className="text-dim">Why, in the AI model's opinion: {f.limits.why}</p></>}
    <List title="Before first use" tone="text-warn" items={f.notes} />
    <div className="grid items-start gap-5 @3xl:grid-cols-2">
      <div>
        <h3 className="font-semibold">Build</h3>
        <Facts rows={[
          ['Compiled with', `${f.build.tool} in ${f.build.seconds} seconds`], ['Board', <Id>{f.board}</Id>], ['Memory', share(f.build.ram)], ['Flash', share(f.build.flash)],
          ['File', <Copyable text={f.build.binary} what="file path" />], ['Size', `${f.build.binary_bytes.toLocaleString()} bytes`], ['SHA-256', <Copyable text={f.build.binary_sha256} what="SHA-256" />],
        ]} />
      </div>
      <Table caption="Pins in the firmware" head={['Name', 'Pin']} rows={Object.entries(f.pins).map(([name, pin]) => [<Id>{name}</Id>, <Id>GPIO{pin}</Id>])} />
    </div>
    {f.family && <Table caption="Fault codes" head={['Code', 'Meaning', 'What to do']} rows={f.fault_codes.map((c) => [<Id>{c.code}</Id>, c.meaning, c.action])} />}
    {f.family && <details><summary className="cursor-pointer font-semibold">Numbers in the firmware ({f.numbers.length})</summary>
      <Table caption="" head={['Name', 'Value', 'Source']} rows={f.numbers.map((n) => [<Id>{n.name}</Id>, `${n.value} ${n.unit}`, n.source])} /></details>}
  </div>
)

/** Every report for one bench test, newest first. An earlier failure stays visible. */
const Reported = ({ reports }: { reports: BenchReport[] }) => reports.length ? (
  <ul className="space-y-1">{reports.map((r, i) => <li key={i}><Badge tone={r.result === 'passed' ? 'good' : 'bad'}>{words(r.result)}</Badge> <span className="text-xs text-dim">Reported by you, {when(r.at)}. {typeof r.value === 'number' && `Measured ${r.value} ${r.unit}. `}{r.note}</span></li>)}</ul>
) : <span className="text-dim">Nothing yet</span>

function TestsView({ t, id }: { t: Tests; id: string }) {
  const bench = useLoad<BenchReport[]>(`/artifacts/${id}/bench-results`)
  return (
    <div className="space-y-4">
      <FoldedList title={`Logic tests on this computer: ${t.logic_tests.filter((x) => x.passed).length} of ${t.logic_tests.length} passed`} items={t.logic_tests.map((x) => <>{!x.passed && <b className="text-bad">Failed: </b>}{x.name}</>)} />
      <List title="Not tested" tone="text-warn" items={t.not_tested} />
      <Table caption="Tests for you to do on the real thing, in this order" head={['Step', 'Do', 'Expect', 'In this report', 'Reported by you']} rows={t.bench_tests.map((b, i) => [i + 1, b.do, b.expect, <span className="whitespace-nowrap">{words(b.result)}</span>,
        bench.data ? <Reported reports={bench.data.filter((r) => r.item === i)} /> : <span className="text-dim">{bench.error ? 'Not known' : 'Loading…'}</span>])} />
      <Problem retry={bench.reload}>{bench.error}</Problem>
      <p className="text-dim">Report what you measured in the <a href="#/safety" className="link">Safety center</a>. This report stays as it was written.</p>
    </div>
  )
}

const VERDICT: Record<string, [string, Tone]> = {
  covered: ['Covered on paper', 'good'], partly: ['Partly', 'warn'], not_covered: ['Not covered', 'bad'],
  needs_physical_test: ['Needs a real test', 'warn'], not_reviewed: ['Not reviewed', 'dim'], not_proven: ['Not proven', 'bad'],
}

const AuditView = ({ a }: { a: Audit }) => a.reviewer ? <AuditJudged a={a} opinions={VERDICT} /> : (
  <div className="space-y-4">
    <p className="font-medium">{a.conclusion}</p>
    <Checks checks={a.checks} />
    {a.requirements.length > 0 && (
      <Table caption="Requirements, in the AI model's opinion" head={['ID', 'Requirement', 'Verdict', 'Reason']} rows={a.requirements.map((r) => {
        const [label, tone] = VERDICT[r.verdict] ?? [r.verdict, 'dim']
        return [<Id>{r.id}</Id>, r.text, <Badge tone={tone}>{label}</Badge>, <div className="space-y-1 text-dim"><p>{r.reason}</p>{r.quote && <p>From {r.source}: <q className="font-mono text-xs break-words">{r.quote}</q></p>}</div>]
      })} />
    )}
    <List title="Calculations that failed or are missing" tone="text-warn" items={a.calculations_failed ?? []} />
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

function view(a: Artifact, shared?: Picking): [string, ReactNode] {
  switch (a.type) {
    case 'ResearchReport': return ['Parts and sources', <ResearchView r={a.content} />]
    case 'CircuitDesign': return ['Circuit', <CircuitView c={a.content} shared={shared} />]
    case 'FirmwarePackage': return ['Firmware', <FirmwareView f={a.content} />]
    case 'TestReport': return ['Tests', <TestsView t={a.content} id={a.id} />]
    case 'AuditReport': return ['Audit', <AuditView a={a.content} />]
    case 'ConceptReport': return ['Concepts', <ConceptView c={a.content} />]
    case 'SystemsReport': return ['Traceability and power', <SystemsView c={a.content} />]
    case 'SoftwarePackage': return ['PC program', <SoftwareView c={a.content} />]
    case 'SimulationReport': return ['Simulation', a.content.family ? <SorterSimulationView c={a.content} /> : <SimulationView c={a.content} />]
    case 'DocumentSet': return ['Documents', <DocumentsView c={a.content} />]
    case 'ProcurementList': return ['Shopping list', <ProcurementView c={a.content} />]
    case 'DiagnosisReport': return ['Diagnosis', <DiagnosisView c={a.content} />]
    case 'InventionBrief': return ['What Dagsmith understood', <BriefView b={a.content} />]
    case 'EngineeringPlan': return ['Requirements and risks', <PlanView p={a.content} />]
    default: return [a.type.replace('Calculation', ' calculations'), <CalculationView c={a.content} />]
  }
}

/** Only a circuit needs a decision before the work goes on. */
function approval(a: Artifact): ReactNode {
  if (a.needs_decision) return <Badge tone="warn" open><span className="whitespace-normal">Waits for you, at the end of this result</span></Badge>
  if (a.decision) return <Badge tone={a.decision.approved ? 'good' : 'bad'}>{a.decision.approved ? 'Approved' : 'Rejected'}</Badge>
  return a.type === 'CircuitDesign' ? 'No decision was made' : 'Not needed'
}

export const About = ({ a }: { a: Artifact }) => (
  <dl className="flex flex-wrap gap-x-5 gap-y-1 text-xs">
    {([
      ['Type', typeName(a.type)], ['Version', a.version], ['Date', when(a.created_at)], ['Agent', words(a.author)],
      ['Written by', a.model.startsWith('fixed rules') ? 'Fixed rules, no AI model' : <span className="text-teal">AI model, {a.model}</span>], ['State', words(a.state)], ['Approval', approval(a)],
      ['Made from', !a.made_with ? 'Not recorded' : Object.entries(a.made_with.inputs).map(([k, v]) => `${typeName(k)} ${v}`).join(', ') || 'Your description'],
      ...(a.made_with?.tools.length ? [['Tools', [...new Set(a.made_with.tools.map((t) => t.tool))].join(', ')]] : []),
      ...(a.made_with?.library ? [['Read from your library', a.made_with.library.read.join(', ')]] : []),
    ] as [string, ReactNode][]).map(([name, value]) => <div key={name} className="flex gap-1.5"><dt className="text-dim">{name}</dt><dd className="min-w-0 break-words">{value}</dd></div>)}
  </dl>
)

function LibraryQuotes({ a }: { a: Artifact }) {
  const used = a.made_with?.library
  if (!used) return null
  return (
    <section aria-label="Quotes from your library" className="space-y-3 border-t border-line pt-3">
      <h3 className="font-semibold">Quotes from your library</h3>
      {used.quotes.map((q, i) => (
        <div key={i} className="space-y-2 rounded-md border border-line p-3">
          <Quote {...q} />
          <div className="border-l-2 border-teal pl-3"><p className="text-xs font-medium text-teal">What the model used it for</p><p className="break-words">{q.used_for}</p></div>
        </div>
      ))}
      <p className="text-dim">{used.quotes.length ? 'Dagsmith checked that these words are in the document, not that they are true or fit this design.' : 'The model saw passages of your documents, but no quote of it was kept.'}</p>
      {used.dropped > 0 && <p className="text-warn">{used.dropped} {used.dropped === 1 ? 'quote was' : 'quotes were'} left out: the words are not in the document.</p>}
    </section>
  )
}

/**
 * One result: what it is, how far it was checked, its content, then the decision if it needs one. Every page shows results through this.
 * `beside`: the page shows `About` and `Proof` next to it, so here one sentence says how far it was checked. A result that waits for a decision keeps both.
 */
export function ArtifactPanel({ a, decided, shared, beside = false }: { a: Artifact; decided: () => Promise<void>; shared?: Picking; beside?: boolean }) {
  const [title, body] = view(a, shared)
  return (
    <Panel title={title} className="@container">
      {/* The decision comes last, so the warnings, the wiring and the checks are read before the buttons. */}
      <div className="space-y-4">{beside && !a.needs_decision ? <p className="text-dim">{PROOF[a.state] ?? words(a.state)}</p> : <><About a={a} /><Proof a={a} /></>}{body}<LibraryQuotes a={a} /><Approval a={a} decided={decided} /></div>
    </Panel>
  )
}
