import { useState, type ReactNode } from 'react'
import { call, useLoad } from '../../api'
import { Badge, Facts, Field, List, Loading, Problem, useAction, useNotify, when, words, type Tone } from '../../ui'
import { Copyable, Table } from '../Table'
import type { Pick } from './Schematic'
import type { Exported, Family, Kind, Measurement, Parsed, Run, RunLine, RunStatus, Signal } from './types'
import { eng } from './units'
import { save, Waves, type Trace } from './Waves'

export const STATUS: Record<RunStatus, [string, Tone]> = { ran: ['Ran', 'accent'], failed: ['Failed', 'bad'], refused: ['Refused', 'warn'], timed_out: ['Took too long', 'bad'] }
export const RunBadge = ({ status }: { status: RunStatus }) => { const [text, tone] = STATUS[status] ?? [words(String(status)), 'dim']; return <Badge tone={tone} open={status !== 'ran'}>{text}</Badge> }
export const KINDS: Record<Kind, string> = { op: 'Operating point', dc: 'DC sweep', tran: 'Over time', ac: 'Over frequency', noise: 'Noise' }

/** A result of a simulation is never green. Green is for what was measured on the real thing. */
const Verdict = ({ m }: { m: Measurement }) => (m.result === 'pass' ? <Badge tone="accent">Agrees</Badge> : m.result === 'fail' ? <Badge tone="bad">Does not agree</Badge> : <span className="text-dim">Nothing to compare with</span>)

export function Measured({ items }: { items: Measurement[] }) {
  return <Table caption="Measurements in the simulation" head={['Name', 'Simulated', 'Expected', 'Tolerance', 'Result']} rows={items.map((m) => [
    m.name, <span className="font-mono">{eng(m.value, m.unit, 6)}</span>, typeof m.expected === 'number' ? <span className="font-mono">{eng(m.expected, m.unit, 6)}</span> : <span className="text-dim">Not given</span>,
    typeof m.tolerance_percent === 'number' ? `±${m.tolerance_percent} %` : <span className="text-dim">Not given</span>, <Verdict m={m} />,
  ])} />
}

/** Every signal as a line. A size of exactly 0 has no decibels (the server writes -6000), so it gives no point. A phase is a line of its own with its own unit. Only the first ones are drawn at once: the server puts the measured signals there. */
export function traces(x: number[], y: Signal[], from = '', first = 3, reduced?: string | null): Trace[] {
  const line = (s: Signal, phase: boolean): Trace => ({ key: `${from}${s.name}${phase ? ' phase' : ''}`, name: `${from}${s.name}${phase ? ' phase' : ''}`, unit: phase ? '°' : s.unit, x, values: phase ? s.phase! : s.unit === 'dB' ? s.values.map((v) => (v !== null && v <= -5999 ? null : v)) : s.values, off: y.indexOf(s) >= first, reduced })
  return [...y.map((s) => line(s, false)), ...y.filter((s) => s.phase).map((s) => line(s, true))]
}

/** True for the lines that belong to the chosen net, or to the chosen part: its current and the voltages at its pins. */
export function lights(pick: Pick | undefined, parsed: Parsed | undefined) {
  const nets = new Set<string>(), ref = pick && 'part' in pick ? pick.part.toLowerCase() : undefined
  if (pick && 'net' in pick) nets.add(pick.net.toLowerCase())
  else if (ref) Object.values(parsed?.components.find((c) => c.ref.toLowerCase() === ref)?.pins ?? {}).forEach((n) => nets.add(n.toLowerCase()))
  return (t: Trace) => {
    const [, kind, what] = /^(v|i)\(([^)]*)\)/.exec(t.name.toLowerCase()) ?? [] // v(a), v(a,b) or i(part), as spice.py names them
    return kind === 'i' ? what === ref : kind === 'v' && what.split(',').some((n) => nets.has(n.trim()))
  }
}

function Varied({ family }: { family: Family }) {
  const names = [...new Map(family.runs.flatMap((r) => r.measurements ?? []).map((m) => [m.name, m])).values()]
  return (
    <section className="space-y-3">
      <h3 className="font-semibold">{family.kind === 'monte_carlo' ? 'Monte Carlo' : words(family.kind)}, {family.runs.length} runs</h3>
      {family.summary.length > 0 && <Table caption="Over all runs" head={['Name', 'Lowest', 'Highest', 'Mean']} rows={family.summary.map((s) => [s.name, ...[s.min, s.max, s.mean].map((v, i) => <span key={i} className="font-mono">{eng(v, s.unit)}</span>)])} />}
      <details><summary className="font-semibold">Every run</summary><div className="mt-2 max-h-96 overflow-auto" tabIndex={0} role="group" aria-label="Every run, scrolls">
        <Table caption="" head={['Run', ...names.map((m) => m.name)]} rows={family.runs.map((r) => [<>{r.label}{r.detail && <span className="block font-normal text-bad">{r.detail}</span>}</>, ...names.map((n) => { const m = r.measurements?.find((x) => x.name === n.name); return <span key={n.name} className={`font-mono ${m?.result === 'fail' ? 'text-bad' : ''}`}>{eng(m?.value, n.unit)}{m?.result === 'fail' && ', does not agree'}</span> })])} />
      </div></details>
    </section>
  )
}

const FORMATS: [string, string][] = [['spice', 'SPICE netlist'], ['ltspice', 'For LTspice'], ['bom_csv', 'Parts list (CSV)']]
export function Export({ netlist }: { netlist: string }) {
  const { busy, error, run } = useAction()
  const say = useNotify()
  const [last, setLast] = useState<Exported>()
  const get = (format: string) => run(async () => {
    setLast(undefined)
    const made = await call<Exported>('/electronics/export', 'POST', { netlist, format })
    save(made.name, made.text)
    setLast(made)
    say(`Made ${made.name}`)
  })
  const r = last?.record
  return (
    <section className="space-y-2">
      <h3 className="font-semibold">Save as a file</h3>
      <div className="flex flex-wrap gap-2">{FORMATS.map(([id, label]) => <button key={id} type="button" className="btn" disabled={busy} onClick={() => get(id)}>{label}</button>)}</div>
      <Problem>{error}</Problem>
      {r && <div className="space-y-2" role="status">
        <p className="break-words">{last.name}: from {r.source_format} to {r.destination_format}, by {r.tool} {r.version}.</p>
        {r.validation && <p className="break-words"><b>Checked:</b> {r.validation}</p>}
        <List title="Take care" tone="text-warn" items={r.warnings ?? []} /><List title="Not in the file" tone="text-warn" items={r.unsupported ?? []} />
      </div>}
    </section>
  )
}

/** Chooses a second run for the same chart. Only a run with a result and the same kind of analysis can lie over this one. */
function Second({ run, id, onChange }: { run: Run; id: string; onChange: (id: string) => void }) {
  const { data, error, reload } = useLoad<RunLine[]>('/electronics/runs?limit=200')
  const others = data?.filter((r) => r.id !== run.id && r.status === 'ran' && r.analysis?.kind === run.analysis.kind)
  if (!others) return error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the runs" lines={1} />
  if (!others.length) return <p className="text-dim">There is no other run with a result and this kind of analysis.</p>
  return <Field label="Second run"><select className="max-w-md" value={id} onChange={(e) => onChange(e.target.value)}><option value="">None</option>{others.map((r) => <option key={r.id} value={r.id}>{r.name}, {r.simulator} {r.version}, {when(r.at)}</option>)}</select></Field>
}

/** The chart of a run, and of a second one over it. */
function Chart({ run, lit }: { run: Run; lit: (t: Trace) => boolean }) {
  const [asked, ask] = useState(false), [id, setId] = useState(''), [other, setOther] = useState<Run>()
  const { busy, error, run: go } = useAction()
  const w = run.waveforms!, first = run.family ? Infinity : 3
  const pick = (next: string) => { setId(next); setOther(undefined); if (next) void go(async () => {
    const found = await call<Run>(`/electronics/runs/${encodeURIComponent(next)}`), x = found.waveforms?.x
    if (found.status !== 'ran' || !x || x.values.length < 2) throw new Error(`${found.name} has no curve.`)
    if (found.analysis.kind !== run.analysis.kind || x.unit !== w.x.unit) throw new Error(`${found.name} is drawn over ${x.name} in ${x.unit || 'no unit'}, not over ${w.x.name} in ${w.x.unit || 'no unit'}, so it cannot lie over this run.`)
    setOther(found)
  }) }
  const o = other?.id === id ? other?.waveforms : undefined
  return (
    <section className="space-y-2">
      <Waves title={`Waveforms of ${run.name}`} traces={[...traces(w.x.values, w.y, '', first, w.reduced ?? null), ...(o ? traces(o.x.values, o.y, 'Second: ', 3, o.reduced ?? null) : [])]} xName={w.x.name} xUnit={w.x.unit} frequency={run.analysis.kind === 'ac' || run.analysis.kind === 'noise'} lit={lit} />
      {w.reduced && <p className="text-dim">{w.reduced}.</p>}
      {o && <p className="text-dim">Second is {other!.name}, {when(other!.at)}.{o.reduced && ` ${o.reduced}.`}{o.x.name !== w.x.name && ` It was drawn over ${o.x.name}, not ${w.x.name}.`}</p>}
      {asked ? <Second run={run} id={id} onChange={pick} /> : <button type="button" className="btn" onClick={() => ask(true)}>Lay another run over this one</button>}
      {busy && <Loading what="Loading the second run" lines={1} />}<Problem>{error}</Problem>
    </section>
  )
}

/** Everything one run gave. A run without a result shows its reason and no chart. */
export function RunView({ run, formula, pick, parsed, action }: { run: Run; formula?: string; pick?: Pick; parsed?: Parsed; action?: ReactNode }) {
  const ran = run.status === 'ran', w = ran ? run.waveforms : null
  return (
    <div className="space-y-5">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-3"><p className="flex flex-wrap items-center gap-x-4"><RunBadge status={run.status} /><span className="font-mono text-xs">{run.simulator} {run.version}</span><span className="text-dim">{KINDS[run.analysis?.kind] ?? ''}, {when(run.at)}{typeof run.seconds === 'number' && `, ${eng(run.seconds, 's', 3)}`}</span></p>{action}</div>
        {ran ? <>{run.detail && <p className="break-words">{run.detail}</p>}<p className="text-dim">This is a simulation. Nothing here was measured on a real circuit.</p></> : <Problem>{run.detail || 'The simulator gave no reason. Look in its log below.'}</Problem>}
      </div>
      {ran && !!run.measurements?.length && <section><Measured items={run.measurements} />{formula && <p className="mt-1 break-words text-dim">Expected values come from: <span className="font-mono text-xs">{formula}</span></p>}</section>}
      {w && (w.x.values.length > 1
        ? <Chart key={run.id} run={run} lit={lights(pick, parsed)} />
        : <Table caption="Values at the operating point" head={['Signal', 'Value']} rows={w.y.map((s) => [s.name, <span className="font-mono">{eng(s.values[0], s.unit)}</span>])} />)}
      {ran && run.family && <Varied family={run.family} />}
      <div className="grid gap-5 md:grid-cols-2"><List title="Warnings" tone="text-warn" items={run.warnings ?? []} /><List title="Assumptions" items={run.assumptions ?? []} /></div>
      {run.log && <details><summary className="font-semibold">Log of the simulator</summary><pre className="code mt-2 max-h-80 whitespace-pre-wrap">{run.log}</pre></details>}
      {run.netlist && <Export netlist={run.netlist} />}
    </div>
  )
}

const shown = (v: unknown): ReactNode => (typeof v === 'number' ? eng(v) : Array.isArray(v) ? v.join(', ') : typeof v === 'boolean' ? (v ? 'Yes' : 'No') : typeof v === 'object' && v ? JSON.stringify(v) : String(v ?? ''))
/** What went into a run. */
export const Inputs = ({ run }: { run: Run }) => (
  <div className="space-y-4">
    <Facts rows={[['Analysis', KINDS[run.analysis?.kind] ?? 'Not known'], ...Object.entries(run.analysis ?? {}).filter(([k, v]) => k !== 'kind' && v !== null && v !== '').map(([k, v]): [string, ReactNode] => [words(k), <span className="font-mono text-xs">{shown(v)}</span>]),
      ['Simulator', `${run.simulator} ${run.version}`], ...(run.netlist_sha256 ? [['Netlist SHA-256', <Copyable text={run.netlist_sha256} what="hash" />] as [string, ReactNode]] : [])]} />
    <div><h3 className="font-semibold">Netlist</h3><pre className="code mt-1 max-h-[30rem]">{run.netlist}</pre></div>
  </div>
)
