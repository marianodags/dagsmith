import { useEffect, type ReactNode } from 'react'
import { call, useLoad } from '../../api'
import { Badge, Empty, Facts, List, Loading, Panel, Problem, useAction, when, type Tone } from '../../ui'
import { FoldedList, Table } from '../Table'
import { eng } from './units'

type Status = 'calculated' | 'simulated' | 'compiled' | 'logic_tested' | 'failed' | 'not_run'
type Item = {
  id: string; name: string; status: Status; detail: string
  measurements?: { name: string; value: number | null; unit: string; expected: string; passed: boolean }[]
  tests?: { name: string; passed: boolean }[]
  firmware?: { bytes: number; ram?: { used: number; of: number }; flash?: { used: number; of: number } }
}
type Build = { id: string; created_at: string; state: 'running' | 'done' | 'failed' | 'interrupted'; items: Item[]; failed: number; seconds: number; error: string }
type Design = {
  name: string; summary: string; not_covered: string[]; assumptions?: string[]
  requirements: { id: string; text: string; acceptance: string; checks: string[] }[]
  blocks: { blocks: { id: string; name: string; parts: string[] }[]; links: [string, string, string][] }
  parts: { id: string; name: string; job: string; url: string; read_on: string; facts: { what: string; value: string; page: string; quote: string; confirmed: boolean }[] }[]
  circuit: { components: { ref: string; name: string; pins: Record<string, string> }[] }
  calculations: { name: string; formula: string; inputs: Record<string, string>; value: number; unit: string; limit: string; result: 'pass' | 'warn' | 'fail'; note: string }[]
  bom: { refs: string[]; name: string; count: number }[]
  bench: { step: string; expect: string }[]
  safety: { needs_a_qualified_person: string[]; danger: string[]; risks: { risk: string; effect: string; measure: string }[] }
}

// Green stays free for a bench test: nothing here was built.
const STATUS: Record<Status, [Tone, string]> = { calculated: ['accent', 'Calculated'], simulated: ['accent', 'Simulated'], compiled: ['accent', 'Compiled'], logic_tested: ['accent', 'Logic tested'], failed: ['bad', 'Failed'], not_run: ['dim', 'Not run'] }
const StatusBadge = ({ status }: { status: Status }) => <Badge tone={STATUS[status][0]} open={status === 'not_run'}>{STATUS[status][1]}</Badge>
const FIT = { pass: ['accent', 'Fits'], warn: ['warn', 'Warning'], fail: ['bad', 'Does not fit'] } as const
const Passed = ({ yes }: { yes: boolean }) => <Badge tone={yes ? 'accent' : 'bad'}>{yes ? 'Inside' : 'Outside'}</Badge>
const Dim = ({ children }: { children: ReactNode }) => <span className="block text-dim">{children}</span>

const share = (x: { used: number; of: number }) => `${x.used.toLocaleString('en')} of ${x.of.toLocaleString('en')} bytes, ${Math.round(100 * x.used / x.of)} %`

function Newest({ build }: { build: Build }) {
  const program = build.items.find((i) => i.firmware)?.firmware, bad = build.items.flatMap((i) => i.tests ?? []).filter((t) => !t.passed)
  const values = build.items.flatMap((i) => (i.measurements ?? []).map((m) => [<>{m.name}<Dim>{i.name}</Dim></>, <span className="font-mono text-xs">{eng(m.value, m.unit)}</span>, m.expected, <Passed yes={m.passed} />]))
  return (
    <div className="space-y-4">
      <p className="text-dim">Started {when(build.created_at)}{build.state === 'done' && `, done in ${Math.round(build.seconds)} s`}</p>
      {build.state === 'running' && <p role="status"><Badge tone="accent" live>Working. This takes a few minutes</Badge></p>}
      {build.state === 'done' && <p role="status">{build.failed ? <Badge tone="bad">{build.failed} {build.failed === 1 ? 'check' : 'checks'} failed</Badge> : <Badge tone="accent">No check failed. It was never built or measured</Badge>}</p>}
      <Problem>{build.error}</Problem>
      {!!build.items.length && <Table caption="Checks" head={['Check', 'State', 'Result']} rows={build.items.map((i) => [i.name, <StatusBadge status={i.status} />, <span className="break-words">{i.detail}</span>])} />}
      {!!values.length && <details><summary className="font-semibold">Simulated values <span className="font-normal text-dim">({values.length})</span></summary><Table caption="" head={['Value', 'Simulated', 'Expected', 'Limit']} rows={values} /></details>}
      <List title="Logic tests that failed" tone="text-bad" items={bad.map((t) => t.name)} />
      {program && <Facts mono rows={[['Firmware file', `${program.bytes.toLocaleString('en')} bytes`], ...(['flash', 'ram'] as const).flatMap((k): [string, string][] => { const x = program[k]; return x ? [[k === 'ram' ? 'Memory' : 'Flash', share(x)]] : [] })]} />}
    </div>
  )
}

function Builds({ path }: { path: string }) {
  const { data, error, reload } = useLoad<Build[]>(`${path}/builds`), start = useAction()
  const running = data?.[0]?.state === 'running'
  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => void reload(), 3000)
    return () => clearInterval(timer)
  }, [running, reload])
  const run = () => start.run(async () => { await call(`${path}/build`, 'POST'); await reload() })
  return (
    <Panel title="Newest check run" action={<button type="button" className="btn-main" disabled={start.busy || running || !data} onClick={run}>{running ? 'Running…' : 'Run all checks'}</button>}>
      <div className="space-y-4">
        <Problem>{start.error}</Problem>
        <Problem retry={reload}>{error}</Problem>
        {!data ? !error && <Loading what="Loading check runs" /> : data.length ? <Newest build={data[0]} /> : <Empty>No check has run yet. It uses the real programs on this computer, such as KiCad and ngspice.</Empty>}
      </div>
    </Panel>
  )
}

/** One of Dagsmith's own designs: what it must do, its numbers, and how far each part was checked. */
export function Reference({ name }: { name: 'power-supply' | 'microfactory' }) {
  const path = `/electronics/reference/${name}`
  const { data: d, error, reload } = useLoad<Design>(path)
  if (!d) return error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the design" lines={6} />
  const names = Object.fromEntries(d.blocks.blocks.map((b) => [b.id, b.name]))
  return (
    <div className="space-y-5">
      <Panel title={d.name}>
        <p>{d.summary}</p>
        <div className="mt-4 rounded-md border border-warn/50 bg-warn/10 px-3 py-2"><List title="Needs a qualified person" tone="text-warn" items={d.safety.needs_a_qualified_person} /></div>
      </Panel>
      <Builds path={path} />
      <Panel title="Requirements"><Table caption="" head={['Number', 'Requirement', 'Good when']} rows={d.requirements.map((r) => [r.id, r.text, r.acceptance])} /></Panel>
      <Panel title="Calculations">
        <Table caption="" head={['Calculation', 'Value', 'Limit', 'Result']} rows={d.calculations.map((c) => [
          <>{c.name}<Dim><span className="font-normal">{c.formula}</span></Dim><Dim><span className="font-normal">{Object.entries(c.inputs).map(([k, v]) => `${k} = ${v}`).join('; ')}</span></Dim></>,
          <span className="whitespace-nowrap font-mono text-xs">{+c.value.toPrecision(4)} {c.unit}</span>, c.limit, <><Badge tone={FIT[c.result][0]}>{FIT[c.result][1]}</Badge>{c.note && <Dim>{c.note}</Dim>}</>])} />
      </Panel>
      <Panel title="Parts and sources">
        <Table caption="" head={['Part', 'What its maker says']} rows={d.parts.map((p) => [
          <>{p.name}<Dim><span className="font-normal">{p.job}</span></Dim>{p.url && <a className="font-normal" href={p.url} target="_blank" rel="noreferrer" aria-label={`Datasheet of ${p.name}`}>Datasheet</a>}{p.read_on && <Dim><span className="font-normal">Read on {p.read_on}</span></Dim>}</>,
          <ul className="space-y-1">{p.facts.map((f) => <li key={f.what}>{f.what}: {f.value}{f.page && <span className="text-dim">, page {f.page}</span>}{f.quote && <span className="text-dim">, "{f.quote}"</span>}{!f.confirmed && <> <Badge tone="warn" open>Not confirmed</Badge></>}</li>)}</ul>])} />
      </Panel>
      <Panel title="Circuit">
        <div className="space-y-4">
          <FoldedList title="Blocks" items={d.blocks.blocks.map((b) => `${b.name}: ${b.parts.join(', ')}`)} />
          <FoldedList title="What goes where" items={d.blocks.links.map(([a, b, what]) => `${names[a]} to ${names[b]}: ${what}`)} />
          <FoldedList title="Wiring" items={d.circuit.components.map((c) => <>{c.ref}, {c.name}: <span className="font-mono text-xs">{Object.entries(c.pins).map(([p, n]) => `${p} = ${n}`).join(', ')}</span></>)} />
          <FoldedList title="Shopping list" items={d.bom.map((b) => `${b.count} x ${b.name} (${b.refs.join(', ')})`)} />
        </div>
      </Panel>
      <Panel title="Safety review">
        <div className="mb-4 rounded-md border border-bad/50 bg-bad/10 px-3 py-2"><List title="Danger" tone="text-bad" items={d.safety.danger} /></div>
        <Table caption="" head={['Risk', 'What happens', 'What to do']} rows={d.safety.risks.map((r) => [r.risk, r.effect, r.measure])} />
      </Panel>
      <Panel title="Bench test, done by a person">
        <p className="mb-2 text-dim">Nobody has done these yet. Keep the order.</p>
        <Table caption="" head={['Step', 'Do this', 'Good when']} rows={d.bench.map((b, i) => [i + 1, b.step, b.expect])} />
      </Panel>
      <Panel title="Not covered"><div className="space-y-4"><List title="What these checks do not prove" items={d.not_covered} />{d.assumptions && <FoldedList title="What the simulations assume" items={d.assumptions} />}</div></Panel>
    </div>
  )
}
