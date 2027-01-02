import { lazy, Suspense, useState } from 'react'
import type { Check } from '../api'
import { Checks } from '../components/Proof'
import { Copyable, Table } from '../components/Table'
import { Badge, Field, List, Loading } from '../ui'

// On its own, because three.js is large. An app that was rebuilt while this page is open no longer has the old file.
const SimulationHologram = lazy(() => import('../components/hologram/SimulationHologram').catch(() => ({ default: () => <p className="text-warn">The 3D replay did not load. Reload the page to try again.</p> })))

export type Point = { t_s: number; moisture: number; reading: number | null; pump_s: number }
type Assumption = { name: string; value: number | string; unit: string; meaning?: string }
export type Scenario = {
  id: string; title: string; hours: number; runs: number; pump_s: number; longest_s: number; water_ml: number; end: string
  series: Point[]; properties: { name: string; passed: boolean }[]
}
type CircuitRun = {
  status: 'ran' | 'not_run' | 'error'; tool: string; summary: string; help: string
  checks: Check[]; assumptions: Assumption[]; not_modelled: string[]
}
type Eda = {
  files: string[]; status: 'checked' | 'problems' | 'not_checked' | 'error'; tool: string; summary: string; help: string
  violations: { severity: string; type: string; text: string; where: string[] }[]; limits: string[]
}
/** The sorting machine: its compiled firmware logic in the digital twin. */
export type SorterSimulation = {
  family: 'microfactory'; simulated_logic: string; findings: string[]; adapted: string[]; not_simulated: string[]; circuit: CircuitRun; kicad: Eda
  scenarios: { id: string; name: string; expect: string; passed: boolean; checks: { name: string; passed: boolean }[]; codes: string[]; noticed_after_s: number | null }[]
}
export type Simulation = {
  family?: undefined
  simulated_logic: string; findings: string[]; scenarios: Scenario[]; assumptions: Assumption[]; not_simulated: string[]
  circuit: CircuitRun; kicad: Eda
}

const W = 600
export const span = (s: number) => (s >= 7200 ? `${+(s / 3600).toFixed(1)} h` : s >= 120 ? `${+(s / 60).toFixed(1)} min` : `${+s.toFixed(1)} s`)

/** Two strips on one time axis: moisture as a line, pump seconds as bars. */
function Chart({ s }: { s: Scenario }) {
  const end = s.series[s.series.length - 1].t_s
  const most = Math.max(...s.series.map((p) => p.pump_s), 0.1)
  const x = (t: number) => (t / end) * W
  const width = Math.max(W / s.series.length, 2)
  return (
    <figure className="min-w-0 rounded-md border border-line bg-ink/25 p-2 sm:p-3">
      <svg viewBox={`0 0 ${W} 170`} className="w-full max-w-4xl rounded border border-line bg-ink" role="img"
        aria-label={`${s.title}: invented soil moisture over ${span(end)}. The pump ran ${s.runs} times, ${s.pump_s} seconds in all, and it ended ${s.end.toLowerCase()}.`}>
        {[0, 50, 100].map((v) => <line key={v} x1={0} x2={W} y1={110 - v} y2={110 - v} className="stroke-line" strokeWidth={1} />)}
        {[0, 50, 100].map((v) => <text key={v} x={4} y={v === 100 ? 20 : 107 - v} className="fill-dim text-[10px]">{v}%</text>)}
        <polyline points={s.series.map((p) => `${x(p.t_s)},${110 - p.moisture}`).join(' ')} className="fill-none stroke-accent" strokeWidth={2} />
        <line x1={0} x2={W} y1={160} y2={160} className="stroke-line" strokeWidth={1} />
        {s.series.filter((p) => p.pump_s > 0).map((p) => (
          <rect key={p.t_s} x={x(p.t_s) - width} y={160 - (p.pump_s / most) * 35} width={width} height={(p.pump_s / most) * 35} className="fill-warn">
            <title>{`Pump on ${p.pump_s} s before ${span(p.t_s)}`}</title>
          </rect>
        ))}
      </svg>
      <figcaption className="mt-1 text-dim">
        <span className="text-accent">Line</span>: invented soil moisture. <span className="text-warn">Bars</span>: when the pump ran. From 0 to {span(end)}.
      </figcaption>
    </figure>
  )
}

const Assumptions = ({ items }: { items: Assumption[] }) => (
    <details className="rounded-md border border-line/70 px-3 py-2">
    <summary className="cursor-pointer font-semibold">Assumptions, all invented ({items.length})</summary>
    <Table caption="" head={['Assumption', 'Value', 'Unit']} rows={items.map((a) => [<span className="font-normal">{a.meaning ?? a.name}</span>, a.value, a.unit])} />
  </details>
)

const Help = ({ children }: { children: string }) => (children ? <p className="text-dim">To add it: <Copyable text={children} what="command" /></p> : null)

function EdaView({ c }: { c: Eda }) {
  return (
    <section aria-label="KiCad design rule check" className="min-w-0 space-y-2 rounded-md border border-line bg-panel/60 p-3">
      <h3 className="font-semibold">KiCad files</h3>
      <p className={c.status === 'checked' ? '' : 'text-warn'}>{c.summary}</p>
      <Help>{c.help}</Help>
      <List title="Files in the project folder" items={c.files.map((f) => <Copyable text={f} what="file path" />)} />
      <List title={`What ${c.tool} says`} tone="text-warn" items={c.violations.map((v) => <><b>{v.severity}</b> {v.text}. <span className="text-dim">{v.where.join(', ')}</span></>)} />
      <List title="Limits" items={c.limits} />
    </section>
  )
}

export const SorterSimulationView = ({ c }: { c: SorterSimulation }) => (
  <div className="space-y-4">
    <h3 className="font-semibold">Firmware logic in the digital twin</h3>
    <p className="rounded-md border border-warn/60 bg-warn/10 p-3">{c.simulated_logic}</p>
    <List title="Result" items={c.findings} />
    <Table caption="All situations, simulated" head={['Situation', 'Expected', 'Checks', 'Fault codes', 'Noticed after']} rows={c.scenarios.map((s) => [
      s.name, s.expect,
      <details><summary className="cursor-pointer"><Badge tone={s.passed ? 'good' : 'bad'}>{s.passed ? `${s.checks.length} held` : `${s.checks.filter((k) => !k.passed).length} broken`}</Badge></summary>
        <List title="" items={s.checks.map((k) => <><span className={k.passed ? 'text-good' : 'text-bad'}>{k.passed ? 'Held' : 'Broken'}.</span> {k.name}</>)} /></details>,
      s.codes.join(', ') || 'none', s.noticed_after_s === null ? '' : `${s.noticed_after_s} s`])} />
    <List title="Where the simulation differs from the twin's own controller" items={c.adapted} />
    <List title="Not tested" tone="text-warn" items={c.not_simulated} />
    <p className="text-dim">{c.circuit.summary}</p>
    <EdaView c={c.kicad} />
  </div>
)

export function SimulationView({ c }: { c: Simulation }) {
  const [id, setId] = useState(c.scenarios[0].id)
  const s = c.scenarios.find((x) => x.id === id) ?? c.scenarios[0]
  return (
    <div className="space-y-4">
      <div className="space-y-4">
        <h3 className="font-semibold">Firmware logic with invented soil</h3>
        <p className="rounded-md border border-warn/60 bg-warn/10 p-3">{c.simulated_logic}</p>
        <List title="Look at this" tone="text-warn" items={c.findings} />
        <Table caption="All situations" head={['Situation', 'Runs', 'Longest run', 'Pump time', 'Water', 'Rules', 'It ended']} rows={c.scenarios.map((x) => {
          const broken = x.properties.filter((p) => !p.passed).length
          return [x.title, x.runs, span(x.longest_s), span(x.pump_s), `${x.water_ml} mL`, <Badge tone={broken ? 'bad' : 'good'}>{broken ? `${broken} broken` : `${x.properties.length} held`}</Badge>, x.end]
        })} />
        <Field label="Situation">
          <select value={s.id} onChange={(e) => setId(e.target.value)}>{c.scenarios.map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}</select>
        </Field>
        <Suspense fallback={<Loading what="Loading the 3D replay" />}>
          <SimulationHologram key={s.id} s={s} flow={Number(c.assumptions.find((a) => a.name === 'pump_flow')?.value) || undefined} />
        </Suspense>
        <Chart s={s} />
        <p>The pump ran {s.runs} times, {span(s.longest_s)} at most, {span(s.pump_s)} in all, and moved {s.water_ml} mL. It ended: {s.end.toLowerCase()}.</p>
        <List title="Rules in this situation" items={s.properties.map((p) => <><span className={p.passed ? 'text-good' : 'text-bad'}>{p.passed ? 'Held' : 'Broken'}.</span> {p.name}</>)} />
        <Assumptions items={c.assumptions} />
        <List title="Not simulated" tone="text-warn" items={c.not_simulated} />
      </div>
      <section aria-label="Pump switch circuit" className="min-w-0 space-y-2 rounded-md border border-line bg-panel/60 p-3">
        <h3 className="font-semibold">Pump switch circuit</h3>
        <p className={c.circuit.status === 'ran' ? '' : 'text-warn'}>{c.circuit.summary}</p>
        <Help>{c.circuit.help}</Help>
        <Checks title={`Checks by ${c.circuit.tool}`} checks={c.circuit.checks} />
        <Assumptions items={c.circuit.assumptions} />
        <List title="Not in this model" items={c.circuit.not_modelled} />
      </section>
      <EdaView c={c.kicad} />
    </div>
  )
}
