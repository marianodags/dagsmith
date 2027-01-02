import { useState } from 'react'
import { useLoad, useOnChange, type Artifact, type BenchReport, type Check, type ProjectWork } from '../api'
import { Badge, Empty, Field, Loading, Page, Panel, Problem, TaskBadge, typeName, when } from '../ui'
import { useWork } from '../work'
import { PLACE } from './Plan'
import type { Calculation } from './DisciplineViews'
import type { Simulation, SorterSimulation } from './SimulationViews'

/** One check of one result. `ran` false: nothing was checked, so there are no counts. */
type Outcome = { kind: string; tool?: string; ran: boolean; passed: number; look?: number; failed: number; text?: string; open: string[] }

const count = (checks: { result: Check['result'] }[]) => {
  const of = (r: Check['result']) => checks.filter((c) => c.result === r).length
  return { passed: of('pass'), look: of('warn'), failed: of('fail') }
}
const passes = (tests: { passed: boolean }[]) => ({ passed: tests.filter((t) => t.passed).length, failed: tests.filter((t) => !t.passed).length })

/** Older reports miss some parts, and newer ones may have more. What is missing is left out, never guessed. */
function simulation(c: Partial<Simulation> | Partial<SorterSimulation>): Outcome[] {
  const { circuit, kicad, scenarios } = c
  const rules = scenarios?.flatMap((s) => ('checks' in s ? s.checks : s.properties))
  return [
    ...(scenarios && rules ? [{ kind: 'Firmware logic on this PC', ran: true, ...passes(rules), text: `${scenarios.length} situations ${c.family ? 'in the digital twin' : 'with invented soil'}.`, open: c.not_simulated ?? [] }] : []),
    ...(circuit ? [{ kind: 'Circuit simulation (ngspice)', tool: circuit.tool, ran: circuit.status === 'ran', ...count(circuit.checks ?? []), text: circuit.summary, open: circuit.not_modelled ?? [] }] : []),
    ...(kicad ? [{ kind: 'Rule check', tool: kicad.tool, ran: kicad.status === 'checked' || kicad.status === 'problems', passed: 0, failed: kicad.violations?.filter((v) => v.severity === 'error').length ?? 0,
      look: kicad.violations?.filter((v) => v.severity !== 'error').length, text: kicad.summary, open: kicad.limits ?? [] }] : []),
  ]
}

/** What was checked in one result. Empty for a result that checks nothing. */
export function outcomes(a: Artifact): Outcome[] {
  switch (a.type) {
    case 'SimulationReport': return simulation(a.content)
    case 'CircuitDesign': return [{ kind: 'Rule check', ran: true, ...count(a.content.checks), text: "Dagsmith's design rules, on paper.", open: a.content.not_covered }]
    case 'FirmwarePackage': return [{ kind: 'Compiled', tool: a.content.build.tool, ran: true, passed: 0, failed: 0, text: 'It compiled. It has never run on a board.', open: [] }]
    case 'TestReport': return [{ kind: 'Firmware logic on this PC', ran: true, ...passes(a.content.logic_tests), open: a.content.not_tested }]
    case 'AuditReport': return [{ kind: 'Paper audit', ran: true, ...count(a.content.checks), text: a.content.conclusion,
      open: [...a.content.requirements.filter((r) => !['covered', 'PASS', 'NOT APPLICABLE'].includes(r.verdict)).map((r) => `${r.id} ${r.text}: ${r.reason}`), ...(a.content.safety ?? []).filter((x) => !['PASS', 'NOT APPLICABLE'].includes(x.verdict)).map((x) => `${x.name}: ${x.reason}`), ...(a.content.calculations_failed ?? [])] }]
    default: {
      if (!a.type.endsWith('Calculation')) return []
      const c = a.content as Calculation
      return [{ kind: 'Formula', ran: true, ...count(c.calculations.flatMap((x) => x.checks.map((k) => ({ result: k.verdict })))), text: `${c.calculations.map((x) => x.name).join(', ')}.`, open: [...c.not_covered, ...c.open_questions] }]
    }
  }
}
const AGENTS = new Set(Object.entries(PLACE).filter(([type]) => /Calculation$|^(SimulationReport|CircuitDesign|FirmwarePackage|TestReport|AuditReport)$/.test(type)).map(([, [, agent]]) => agent))

/** A dial of what failed, needs a look and passed. The same counts stand below it in words. */
function Ring({ parts, text }: { parts: [number, string][]; text: string }) {
  const sum = parts.reduce((n, [x]) => n + x, 0)
  let at = 0
  return (
    <svg aria-hidden viewBox="0 0 44 44" className="size-14 shrink-0" fill="none" strokeWidth="4">
      <circle cx="22" cy="22" r="18" className="stroke-line" strokeDasharray="1.5 2.2" />
      {parts.map(([n, tint]) => { const from = at; at += n; return n > 0 && <circle key={tint} cx="22" cy="22" r="18" pathLength={sum} className={tint} strokeDasharray={`${n} ${sum}`} strokeDashoffset={-from} transform="rotate(-90 22 22)" /> })}
      <text x="22" y="26.5" textAnchor="middle" className="fill-text stroke-none font-display text-[13px] font-semibold">{text}</text>
    </svg>
  )
}

function Line({ project, a, o, real = false }: { project: string; a: Artifact; o: Outcome; real?: boolean }) {
  const sum = o.failed + (o.look ?? 0) + o.passed
  return (
    <li className="card space-y-2">
      <div className="flex items-center gap-3">
        <Ring parts={o.ran ? [[o.failed, 'stroke-bad'], [o.look ?? 0, 'stroke-warn'], [o.passed, real ? 'stroke-good' : 'stroke-accent']] : []} text={o.ran && sum ? String(sum) : o.ran ? '✓' : '–'} />
        <div className="min-w-0"><p className="font-display text-base font-semibold">{o.kind}</p>
          <span className="block text-xs text-dim"><a className="link" href={`#/workspace/${project}/${a.id}`}>{typeName(a.type)}, version {a.version}</a>, {when(a.created_at)}</span></div>
      </div>
      <p className="flex flex-wrap gap-x-4">
        {!o.ran && <Badge tone="warn" open>No result</Badge>}
        {o.ran && o.failed > 0 && <Badge tone="bad">{o.failed} failed</Badge>}
        {o.ran && !!o.look && <Badge tone="warn">{o.look} to look at</Badge>}
        {/* Green is only for what a person saw on the real thing. */}
        {o.ran && o.passed > 0 && <Badge tone={real ? 'good' : 'accent'}>{o.passed} passed</Badge>}
        {o.tool && <span className="font-mono text-xs leading-6 text-dim">{o.tool}</span>}
      </p>
      {o.text && <p className="break-words text-dim">{o.text}</p>}
      {o.open.length > 0 && <details><summary className="text-warn">Not tested or not covered ({o.open.length})</summary><ul className="mt-1 list-disc space-y-1 break-words pl-5 marker:text-dim">{o.open.map((x, i) => <li key={i}>{x}</li>)}</ul></details>}
    </li>
  )
}

function Bench({ project, a }: { project: string; a: Extract<Artifact, { type: 'TestReport' }> }) {
  const { data, error, reload } = useLoad<BenchReport[]>(`/artifacts/${a.id}/bench-results`)
  if (!data) return <li className="card">{error ? <Problem retry={reload}>Bench results: {error}</Problem> : <Loading what="Loading bench results" lines={1} />}</li>
  const steps = a.content.bench_tests, last = steps.map((_, i) => data.find((r) => r.item === i)) // the newest report comes first
  const earlier = data.filter((r) => r.result === 'failed' && last[r.item] !== r).length
  return <Line project={project} a={a} real o={{
    kind: 'Bench, reported by you', ran: data.length > 0, passed: last.filter((r) => r?.result === 'passed').length, failed: last.filter((r) => r?.result === 'failed').length,
    text: data.length ? `You reported ${last.filter(Boolean).length} of ${steps.length} steps.${earlier ? ` Earlier reports that failed: ${earlier}.` : ''}` : 'You reported nothing yet.', open: steps.filter((_, i) => !last[i]).map((s) => s.do),
  }} />
}

/** Everything that was checked in these results, one line for each kind of check. */
export const Outcomes = ({ project, artifacts }: { project: string; artifacts: Artifact[] }) => (
  <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,19rem),1fr))] gap-3">
    {artifacts.flatMap((a) => [...outcomes(a).map((o, i) => <Line key={`${a.id} ${i}`} project={project} a={a} o={o} />), a.type === 'TestReport' && <Bench key={`${a.id} bench`} project={project} a={a} />])}
  </ul>
)

function ProjectTests({ p }: { p: ProjectWork }) {
  const { data, error, reload } = useLoad<Artifact[]>(`/projects/${p.id}/artifacts`)
  useOnChange(p.results.map((r) => r.id).join(), reload)
  const all = data?.filter((a) => outcomes(a).length) ?? []
  const newest = all.filter((a, i) => all.findIndex((x) => x.type === a.type) === i), older = all.filter((a) => !newest.includes(a))
  const before = newest.filter((a) => !p.tasks.some((t) => t.id === a.task_id)), now = newest.filter((a) => !before.includes(a))
  const failed = p.tasks.filter((t) => t.status === 'failed' && AGENTS.has(t.agent))
  return (
    <Panel title={p.name} action={<a className="link" href={`#/workspace/${p.id}`}>Open the workspace</a>}>
      <div className="space-y-3">
        <Problem retry={reload}>{error}</Problem>
        {!data && !error && <Loading what="Loading results" />}
        {failed.length > 0 && (
          <ul aria-label="Failed tasks" className="space-y-2 rounded-md border border-bad/50 bg-bad/10 px-3 py-2">
            {failed.map((t) => <li key={t.id}><div className="flex flex-wrap justify-between gap-x-4"><a className="link font-medium" href={`#/projects/${p.id}/plan`}>{t.title}</a><TaskBadge status={t.status} /></div><p className="break-words">{t.note || 'No reason was recorded.'}</p></li>)}
          </ul>
        )}
        {now.length > 0 && <Outcomes project={p.id} artifacts={now} />}
        {before.length > 0 && <div><p className="text-warn">From an earlier plan. The latest plan has not made its own yet.</p><Outcomes project={p.id} artifacts={before} /></div>}
        {older.length > 0 && <details><summary className="font-semibold">Older versions ({older.length})</summary><Outcomes project={p.id} artifacts={older} /></details>}
        {data && !all.length && !failed.length && <p className="text-dim">Nothing was simulated or tested yet.</p>}
      </div>
    </Panel>
  )
}

export function Testing() {
  const { projects, error, reload } = useWork()
  const [only, setOnly] = useState('')
  const started = projects?.filter((p) => p.tasks.length || p.results.length) ?? []
  const shown = started.filter((p) => !only || p.id === only)
  return (
    <Page art="testing" title="Simulation and tests" about="What was calculated, simulated, tested and audited in every active project. Only a bench test is done on the real thing, and only you can report it."
      action={<><a className="btn" href="#/safety">Report a bench test</a></>}>
      {started.length > 1 && <section aria-label="Filter validation results" className="flex flex-wrap items-end gap-3 rounded-md border border-line bg-panel/60 p-3">
        <div className="min-w-48 flex-1 sm:max-w-sm"><Field label="Project"><select value={only} onChange={(e) => setOnly(e.target.value)}><option value="">All projects</option>{started.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field></div>
        {only && <button type="button" className="btn-quiet min-h-9" onClick={() => setOnly('')}>Clear filter</button>}
        <p role="status" className="ml-auto text-xs text-dim">Showing {shown.length} of {started.length} projects</p>
      </section>}
      <Problem retry={() => void reload()}>{error}</Problem>
      {!projects ? !error && <Loading what="Loading projects" /> : !started.length && <Empty action={<a className="btn" href="#/projects">Open projects</a>}>No project has a plan yet. Plan one, and its simulations and tests appear here.</Empty>}
      {projects && started.length > 0 && shown.length === 0 && <Empty action={<button type="button" className="btn" onClick={() => setOnly('')}>Show all projects</button>}>No project matches this filter.</Empty>}
      <div className="space-y-4">{shown.map((p) => <ProjectTests key={p.id} p={p} />)}</div>
    </Page>
  )
}
