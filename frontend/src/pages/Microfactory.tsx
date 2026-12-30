import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { call, useLoad } from '../api'
import { Reference } from '../components/electronics/Reference'
import { VisionLab } from '../components/microfactory/VisionLab'
import { Table } from '../components/Table'
import { useStill } from '../motion'
import { Badge, Empty, Facts, Field, List, Loading, Page, Panel, Problem, Tabs, TaskBadge, useAction, when, words, type Tone } from '../ui'
import { useWork } from '../work'

type Event = { at: number; do: string; color?: string; shape?: string; fault?: string }
type Design = {
  name: string; summary: string; not_covered: string[]; colors: string[]; shapes: string[]; faults: Record<string, string>; states: string[]; max_seconds: number
  requirements: { id: string; text: string; acceptance: string; shown_by: string[] }[]
  subsystems: { name: string; parts: string; interface: string }[]
  messages: { way: string; word: string; fields: string; rule: string }[]
  decisions: { chosen: string; instead_of: string; why: string }[]
  facts: { what: string; value: string; url: string; page: string; meaning: string }[]
  calculations: { name: string; formula: string; inputs: string; value: number; unit: string; note: string }[]
  codes: { code: string; meaning: string; action: string }[]
  geometry: { entry: number; camera: number; end: number; size: number; bins: Record<string, number> }
  scenarios: { id: string; name: string; expect: string }[]
}
type Line = { t: number; who: string; kind: string; text: string }
type RunLine = { id: string; project_id: string | null; kind: 'run' | 'check'; name: string; scenario: string | null; at: string; took: number; summary: Record<string, unknown> }
type Summary = { put_in: number; waiting: number; recorded: number; in_the_right_bin: number; unknown_bin: number; faults: number; per_minute: number | null; seconds: number; seed: number }
type Run = RunLine & { result: { log: Line[]; trace: unknown[][]; trace_fields: string[]; seconds: number; looks: { t: number; category: string; confidence: number; shape: string; why: string }[] } }
type Judged = { id: string; name: string; expect: string; passed: boolean; checks: { name: string; passed: boolean }[]; codes: string[]; noticed_after_s: number | null; action: string; log: Line[] }
type Round = RunLine & { summary: { passed: number; of: number }; result: { scenarios: Judged[]; requirements: { id: string; text: string; shown_by: string[]; state: string }[] } }
type Frame = {
  t: number; state: string; code: string; speed: number; motor: boolean; angle: number; chute: number; entry: number; bins: number[]; supply: number; stopped: boolean; ready: boolean; link: boolean; camera: boolean
  faults: string[]; items: [number, string, string, number, string][]; counts: Record<string, number>; recorded: number; fault_count: number
}

const PAINT: Record<string, string> = { red: '#ff5d5d', green: '#4fd17a', blue: '#5b8cff', yellow: '#f0d24a', white: '#e8ecf5', unknown: '#8fa0bd' }
const at = (tab: string, id = '') => { location.hash = `#/microfactory/${tab}${id && `/${id}`}` }
const cap = (s: string) => words(s.charAt(0).toUpperCase() + s.slice(1)) // `words` keeps the first letter as it is
const clock = (t: number) => `${t.toFixed(1)} s`
// Never green: nothing here was built.
const Twin = () => <Badge tone="warn" open>Simulated. No real machine</Badge>
const LogLines = ({ lines }: { lines: Line[] }) => (
  <ol className="space-y-1">{lines.map((x, i) => (
    <li key={i} className="flex gap-3"><span className="w-14 shrink-0 text-right font-mono text-xs leading-6 text-dim">{clock(x.t)}</span>
      <span className={`min-w-0 break-words ${x.kind === 'fault' ? 'text-warn' : ''}`}><span className="text-dim">{cap(x.who)}: </span>{x.text}</span></li>))}</ol>
)

function Shape({ x, y, color, shape }: { x: number; y: number; color: string; shape: string }) {
  const fill = PAINT[color]
  return shape === 'square' ? <rect x={x - 11} y={y - 22} width="22" height="22" fill={fill} /> : shape === 'triangle' ? <path d={`M${x - 12} ${y}h24l-12-23z`} fill={fill} /> : <circle cx={x} cy={y - 12} r="12" fill={fill} />
}

/** The machine from the side, drawn only from one stored picture of the twin. */
function Machine({ f, g }: { f: Frame; g: Design['geometry'] }) {
  const left = 40, belt = 96, end = left + g.end, turn = (a: number, r: number) => [end + 14 - r * Math.cos(a * Math.PI / 180), belt + 12 + r * Math.sin(a * Math.PI / 180)]
  const [cx, cy] = turn(f.angle, 58), blocked = (v: number) => v < 2000
  const marks = Math.round(f.t * 1000) % 24
  return (
    <svg viewBox="0 0 640 250" className="w-full" role="img" aria-label={`Belt with ${f.items.length} objects at ${clock(f.t)}, state ${words(f.state)}`}>
      <g fill="none" stroke="currentColor" className="text-line" strokeWidth="2">
        <path d={`M${left - 10} ${belt}H${end}M${left - 10} ${belt + 20}H${end}`} /><circle cx={left - 10} cy={belt + 10} r="10" /><circle cx={end} cy={belt + 10} r="10" />
        <path d={`M${left + 40} ${belt + 22}v90M${end - 150} ${belt + 22}v90`} />
      </g>
      {f.speed > 0 && <path d={`M${left} ${belt + 10}H${end - 6}`} className="stroke-accent" strokeWidth="3" strokeDasharray="6 18" strokeDashoffset={-marks} />}
      <g className={blocked(f.entry) ? 'text-warn' : 'text-accent'}><path d={`M${left + g.entry} ${belt - 46}V${belt - 2}`} stroke="currentColor" strokeWidth="2" strokeDasharray="3 3" /></g>
      <circle cx={left + g.entry} cy={belt - 60} r="6" className={f.ready ? 'fill-good' : 'fill-raised'} />
      <g className={f.camera ? 'text-accent' : 'text-bad'} fill="none" stroke="currentColor" strokeWidth="2">
        <rect x={left + g.camera - 16} y={belt - 82} width="32" height="20" rx="3" />
        {f.state === 'CLASSIFYING' && <path d={`M${left + g.camera - 6} ${belt - 62}L${left + g.camera - 22} ${belt - 2}h44L${left + g.camera + 6} ${belt - 62}`} fill="currentColor" fillOpacity="0.15" stroke="none" />}
      </g>
      {f.items.filter((x) => x[4] === 'belt').map(([id, color, shape, x]) => <Shape key={id} x={left + x} y={belt - 1} color={color} shape={shape} />)}
      {f.items.filter((x) => x[4] !== 'belt').map(([id, color, shape]) => <Shape key={id} x={cx} y={cy + 6} color={color} shape={shape} />)}
      <path d={`M${end + 14} ${belt + 12}L${cx} ${cy}`} className="stroke-text" strokeWidth="7" strokeLinecap="round" />
      {Object.entries(g.bins).map(([name, a], i) => {
        const [x, y] = turn(a, 100)
        return <g key={name}>
          <path d={`M${x - 19} ${y - 14}v28h38v-28`} fill="none" stroke={PAINT[name]} strokeWidth={blocked(f.bins[i]) ? 5 : 2.5} />
          <text x={x} y={y + 6} textAnchor="middle" className="fill-text font-mono text-[15px]">{f.counts[name]}</text>
          <text x={x} y={y + 28} textAnchor="middle" className="fill-dim text-[12px]">{name}</text>
        </g>
      })}
      <text x={left + g.entry} y={belt - 72} textAnchor="middle" className="fill-dim text-[12px]">Ready lamp</text>
      <text x={left + g.camera} y={belt - 87} textAnchor="middle" className="fill-dim text-[12px]">Camera</text>
      {f.stopped && <text x={left + 200} y={belt + 60} textAnchor="middle" className="fill-bad text-[17px] font-semibold">EMERGENCY STOP: power is cut</text>}
    </svg>
  )
}

function Player({ run, design }: { run: Run; design: Design }) {
  const still = useStill()
  const frames = useMemo(() => run.result.trace.map((row) => Object.fromEntries(run.result.trace_fields.map((k, i) => [k, row[i]])) as unknown as Frame), [run])
  const [now, setNow] = useState(0), [playing, play] = useState(!still), [speed, setSpeed] = useState(2)
  const last = frames.length - 1
  useEffect(() => {
    if (!playing) return
    const timer = setInterval(() => setNow((n) => Math.min(last, n + speed)), 50)
    return () => clearInterval(timer)
  }, [playing, speed, last])
  const f = frames[now], ended = now >= last
  if (!f) return <Empty>This run has no pictures.</Empty>
  const code = design.codes.find((c) => c.code === f.code), log = run.result.log.filter((x) => x.t <= f.t && x.kind !== 'state'), look = run.result.looks.filter((x) => x.t <= f.t).at(-1)
  const trouble = f.state === 'FAULT' || f.state === 'EMERGENCY_STOP', s = run.summary as unknown as Summary
  return (
    <div className="space-y-5">
      <Panel title={run.name} action={<Twin />}>
        <div className="space-y-3">
          <Machine f={f} g={design.geometry} />
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" className="btn-main" onClick={() => { if (ended) setNow(0); play(ended || !playing) }}>{ended ? 'Play again' : playing ? 'Pause' : 'Play'}</button>
            <label className="flex min-w-40 grow items-center gap-3"><span className="sr-only">Time in the run</span>
              <input type="range" min={0} max={last} value={now} aria-valuetext={clock(f.t)} onChange={(e) => { play(false); setNow(+e.target.value) }} className="grow p-0" /><span className="whitespace-nowrap font-mono text-xs">{clock(f.t)} / {run.result.seconds} s</span></label>
            <label className="flex items-center gap-2">Speed<select className="w-auto" value={speed} onChange={(e) => setSpeed(+e.target.value)}>{[1, 2, 4, 8].map((x) => <option key={x} value={x}>{x} x</option>)}</select></label>
          </div>
          <p className="text-dim">This plays back what the twin worked out before. Nothing is running now.</p>
        </div>
      </Panel>
      <div className="grid items-start gap-5 lg:grid-cols-2 min-[1440px]:grid-cols-3">
        <Panel title="Machine at this moment">
          <p className="mb-2"><Badge tone={trouble ? 'bad' : f.state === 'IDLE' ? 'dim' : 'accent'}>{words(f.state)}</Badge></p>
          {trouble && <p className="mb-2 rounded-md border border-warn/50 bg-warn/10 px-3 py-2">{code ? `${code.meaning}. ${code.action}.` : 'The emergency stop was pressed.'} Only a person can end this.</p>}
          <Facts mono rows={[['Belt speed', `${f.speed} mm/s`], ['Motor', f.motor ? 'On' : 'Off'], ['Chute', `${f.angle}°, wanted ${f.chute}°`], ['Entry sensor', `${f.entry} of 4095`], ['Bin sensors', f.bins.join(', ')], ['Supply', `${(f.supply / 1000).toFixed(2)} V`],
            ['Cable to the host', f.link ? 'Works' : 'Cut'], ['Camera', f.camera ? 'Works' : 'No picture'], ['Ready lamp', f.ready ? 'On' : 'Off'], ['Faults put in', f.faults.map((x) => design.faults[x]).join('; ') || 'None']]} />
        </Panel>
        <Panel title="Work so far">
          <Facts mono rows={[['Recorded objects', f.recorded], ['Reported faults', f.fault_count], ...Object.entries(f.counts).map(([k, v]): [string, ReactNode] => [`In bin ${k}`, v]),
            ['Last answer of the camera', look ? `${look.category}, ${Math.round(look.confidence * 100)}% sure, ${look.shape}` : 'None yet']]} />
          <h3 className="mt-4 font-semibold">Whole run</h3>
          <Facts mono rows={[['Objects put in', s.put_in], ['In the right bin', s.in_the_right_bin], ['In the unknown bin', s.unknown_bin], ['Still waiting at the end', s.waiting], ['Objects a minute', s.per_minute ?? 'None recorded'], ['Random seed', s.seed]]} />
        </Panel>
        <Panel title="Events until now"><div className="max-h-96 overflow-y-auto" tabIndex={0} role="region" aria-label="Events">{log.length ? <LogLines lines={[...log].reverse()} /> : <p className="text-dim">Nothing yet.</p>}</div></Panel>
      </div>
    </div>
  )
}

const DO: Record<string, string> = { object: 'Put an object on the belt', fault: 'Break something', fix: 'Repair it', stop: 'Press the emergency stop', release: 'Release the emergency stop', clear: 'Clear the belt by hand', reset: 'Press the reset button' }
const say = (e: Event, d: Design) => (e.do === 'object' ? `A ${e.color} ${e.shape} comes` : e.do === 'fault' ? d.faults[e.fault!] : e.do === 'fix' ? `Repaired: ${d.faults[e.fault!]}` : DO[e.do])

function Start({ design, done }: { design: Design; done: (id: string) => void }) {
  const { projects } = useWork()
  const { busy, error, run } = useAction()
  const [choice, setChoice] = useState('normal'), [events, setEvents] = useState<Event[]>([{ at: 1, do: 'object', color: 'red', shape: 'disc' }])
  const [next, setNext] = useState({ at: '3', do: 'object', color: 'green', shape: 'disc', fault: Object.keys(design.faults)[0] })
  const own = choice === 'own', known = design.scenarios.find((s) => s.id === choice), project = projects?.find((p) => p.name === design.name)
  const add = () => {
    const e: Event = { at: +next.at, do: next.do, ...(next.do === 'object' ? { color: next.color, shape: next.shape } : next.do === 'fault' || next.do === 'fix' ? { fault: next.fault } : {}) }
    setEvents([...events, e].sort((a, b) => a.at - b.at))
  }
  const go = () => run(async () => {
    const seconds = Math.min(design.max_seconds, Math.max(20, ...events.map((e) => e.at + 15)))
    done((await call<Run>('/microfactory/runs', 'POST', { ...(own ? { events, seconds } : { scenario: choice }), project_id: project?.id })).id)
  })
  const pick = (key: keyof typeof next, label: string, options: [string, string][]) => (
    <Field label={label}><select value={next[key]} onChange={(e) => setNext({ ...next, [key]: e.target.value })}>{options.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></Field>
  )
  return (
    <Panel title="Start a run">
      <div className="space-y-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-0 grow sm:max-w-md"><Field label="What happens"><select value={choice} onChange={(e) => setChoice(e.target.value)}>
            <option value="normal">Normal work: eight objects</option>{design.scenarios.map((s) => <option key={s.id} value={s.id}>{s.id} {s.name}</option>)}<option value="own">My own run</option></select></Field></div>
          <button type="button" className="btn-main" disabled={busy || (own && !events.length)} onClick={go}>{busy ? 'Working it out…' : 'Run the twin'}</button>
        </div>
        {known && <p className="text-dim">It should: {known.expect}.</p>}
        {own && <>
          <div className="grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Field label="At second"><input type="number" min={0} max={design.max_seconds} step="0.1" value={next.at} onChange={(e) => setNext({ ...next, at: e.target.value })} /></Field>
            {pick('do', 'Action', Object.entries(DO))}
            {next.do === 'object' && pick('color', 'Colour', design.colors.map((c) => [c, cap(c)]))}
            {next.do === 'object' && pick('shape', 'Shape', design.shapes.map((c) => [c, cap(c)]))}
            {(next.do === 'fault' || next.do === 'fix') && pick('fault', 'What', Object.entries(design.faults))}
            <button type="button" className="btn" disabled={next.at === '' || !(+next.at >= 0 && +next.at <= design.max_seconds) || events.length >= 100} onClick={add}>Add</button>
          </div>
          <ul className="space-y-1">{events.map((e, i) => <li key={i} className="flex items-center gap-3"><span className="w-14 text-right font-mono text-xs text-dim">{clock(e.at)}</span><span className="min-w-0 break-words">{say(e, design)}</span>
            <button type="button" className="btn-quiet ml-auto" aria-label={`Remove ${say(e, design)} at ${clock(e.at)}`} onClick={() => setEvents(events.filter((_, j) => j !== i))}>Remove</button></li>)}</ul>
        </>}
        <Problem>{error}</Problem>
      </div>
    </Panel>
  )
}

function Shown({ id, design }: { id: string; design: Design }) {
  const { data, error, reload } = useLoad<Run>(`/microfactory/runs/${encodeURIComponent(id)}`)
  if (!data) return error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the run" lines={6} />
  return data.kind === 'run' ? <Player run={data} design={design} /> : <Empty>This is a round of checks. It stands under Fault tests.</Empty>
}

type List_ = ReturnType<typeof useLoad<RunLine[]>>

function MachineTab({ id, design, runs }: { id?: string; design: Design; runs: List_ }) {
  const show = id || runs.data?.find((r) => r.kind === 'run')?.id
  return (
    <div className="space-y-5">
      <Start design={design} done={(made) => { at('machine', made); void runs.reload() }} />
      <Problem retry={runs.reload}>{runs.error}</Problem>
      {show ? <Shown key={show} id={show} design={design} /> : runs.data && <Empty>No run yet. Start one, and the machine shows here.</Empty>}
    </div>
  )
}

const REQUIREMENT: Record<string, Tone> = { 'shown in the twin': 'accent', failed: 'bad', 'not shown': 'dim' }

function Checks({ design, runs }: { design: Design; runs: List_ }) {
  const { projects } = useWork()
  const { busy, error, run } = useAction()
  const newest = runs.data?.find((r) => r.kind === 'check')
  const go = () => run(async () => { await call('/microfactory/checks', 'POST', { project_id: projects?.find((p) => p.name === design.name)?.id }); await runs.reload() })
  return (
    <Panel title="Break it on purpose" action={<button type="button" className="btn-main" disabled={busy} onClick={go}>{busy ? 'Breaking things…' : 'Run every fault'}</button>}>
      <div className="space-y-4">
        <Twin />
        <Problem>{error}</Problem>
        <Problem retry={runs.reload}>{runs.error}</Problem>
        {newest ? <RoundView key={newest.id} id={newest.id} /> : runs.data ? <Empty>No round yet. It breaks the virtual machine in {design.scenarios.length} ways and reads the log of each.</Empty> : !runs.error && <Loading what="Loading rounds" />}
      </div>
    </Panel>
  )
}

function RoundView({ id }: { id: string }) {
  const { data, error, reload } = useLoad<Round>(`/microfactory/runs/${id}`)
  if (!data) return error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the round" lines={6} />
  const { passed, of } = data.summary
  return (
    <div className="space-y-5">
      <p role="status"><Badge tone={passed === of ? 'accent' : 'bad'}>{passed} of {of} held in the twin</Badge> <span className="text-dim">{when(data.at)}, in {data.took} s</span></p>
      <Table caption="Faults" head={['Fault', 'Result', 'Noticed after', 'What the log shows']} rows={data.result.scenarios.map((s) => [
        <>{s.id !== 'normal' && s.id} {s.name}<span className="block font-normal text-dim">{s.expect}</span></>,
        <Badge tone={s.passed ? 'accent' : 'bad'}>{s.passed ? 'Held' : 'Did not hold'}</Badge>,
        <span className="whitespace-nowrap font-mono text-xs">{s.noticed_after_s === null ? 'No stop' : `${s.noticed_after_s} s`}</span>,
        <div className="space-y-1">
          {s.codes.length > 0 && <p className="font-mono text-xs">{s.codes.join(', ')}</p>}{s.action && <p>For the person: {s.action}</p>}
          {s.checks.some((c) => !c.passed) && <List title="Did not hold" tone="text-bad" items={s.checks.filter((c) => !c.passed).map((c) => c.name)} />}
          <details><summary className="w-fit text-dim hover:text-text">Checks ({s.checks.length})</summary><ul className="list-disc pl-5">{s.checks.map((c) => <li key={c.name}>{c.passed ? 'Held' : 'Did not hold'}: {c.name}</li>)}</ul></details>
          <details><summary className="w-fit text-dim hover:text-text">Log</summary><LogLines lines={s.log} /></details>
        </div>])} />
      <Table caption="Requirements" head={['Number', 'It must', 'State', 'Shown by']} rows={data.result.requirements.map((r) => [r.id, r.text, <Badge tone={REQUIREMENT[r.state]} open={r.state === 'not shown'}>{cap(r.state)}</Badge>, r.shown_by.join(', ')])} />
      <p className="text-dim">Held means that the rules worked in the simulation. It says nothing about real parts.</p>
    </div>
  )
}

const DesignTab = ({ d }: { d: Design }) => (
  <div className="space-y-5">
    <Panel title="What it is"><p>{d.summary}</p></Panel>
    <Panel title="Requirements"><Table caption="" head={['Number', 'It must', 'Good when']} rows={d.requirements.map((r) => [r.id, r.text, r.acceptance])} /></Panel>
    <Panel title="Architecture">
      <div className="space-y-4">
        <Table caption="Parts of the system" head={['Part', 'Made of', 'What it gives or takes']} rows={d.subsystems.map((s) => [s.name, s.parts, s.interface])} />
        <Table caption="Frames on the cable. No word moves a motor" head={['Word', 'Way', 'Fields', 'Rule']} rows={d.messages.map((m) => [<span className="font-mono text-xs">{m.word}</span>, m.way, m.fields || 'None', m.rule])} />
        <Table caption="Faults" head={['Code', 'Meaning', 'What a person does']} rows={d.codes.map((c) => [<span className="font-mono text-xs">{c.code}</span>, c.meaning, c.action])} />
        <Table caption="Decisions" head={['Chosen', 'Instead of', 'Why']} rows={d.decisions.map((x) => [x.chosen, x.instead_of, x.why])} />
      </div>
    </Panel>
    <Panel title="Numbers from makers and shops">
      <Table caption="Candidates, not a parts list" head={['What', 'Value', 'Meaning here']} rows={d.facts.map((f) => [<>{f.what} <a className="font-normal" href={f.url} target="_blank" rel="noreferrer" aria-label={`Source of ${f.what}`}>Source</a>{f.page && <span className="font-normal text-dim">, {f.page}</span>}</>, f.value, f.meaning])} />
    </Panel>
    <Panel title="First calculations"><Table caption="" head={['What', 'Value', 'Inputs', 'Note']} rows={d.calculations.map((c) => [<>{c.name}<span className="block font-normal text-dim">{c.formula}</span></>, <span className="whitespace-nowrap font-mono text-xs">{c.value} {c.unit}</span>, c.inputs, c.note])} /></Panel>
    <Panel title="Not covered"><List title="What this does not prove" tone="text-warn" items={d.not_covered} /></Panel>
  </div>
)

const History = ({ runs }: { runs: List_ }) => (
  <Panel title="Kept runs">
    <Problem retry={runs.reload}>{runs.error}</Problem>
    {!runs.data ? !runs.error && <Loading what="Loading runs" /> : !runs.data.length ? <Empty>No run yet.</Empty>
      : <Table caption="The newest 50" head={['Run', 'Date', 'Result']} rows={runs.data.map((r) => [r.kind === 'run' ? <a href={`#/microfactory/machine/${r.id}`}>{r.name}</a> : r.name, when(r.at),
        r.kind === 'check' ? `${r.summary.passed} of ${r.summary.of} held` : `${r.summary.in_the_right_bin} of ${r.summary.put_in} in the right bin, ${r.summary.faults} faults reported`])} />}
  </Panel>
)

function Team({ name }: { name: string }) {
  const { projects } = useWork()
  const p = projects?.find((x) => x.name === name)
  if (!projects) return <Loading what="Loading the project" />
  if (!p) return <Empty>There is no project with the name {name} yet. Create one under Projects, and its agents show here.</Empty>
  return (
    <Panel title="Agents on this project" action={<a href={`#/projects/${p.id}`}>Open the project</a>}>
      {p.tasks.length ? <Table caption="" head={['Agent', 'Task', 'State', 'Waits for', 'Result']} rows={p.tasks.map((t) => {
        const made = p.results.find((r) => r.task_id === t.id)
        return [cap(t.agent), t.title, <><TaskBadge status={t.status} />{t.note && <span className="block break-words text-warn">{t.note}</span>}</>, t.needs.join(', ') || 'Nothing', made ? <a href={`#/workspace/${p.id}/${made.id}`}>{made.type}, version {made.version}</a> : 'None yet']
      })} /> : <Empty>This project has no plan yet.</Empty>}
    </Panel>
  )
}

/** `#/microfactory/<tab>/<run>`. */
export function Microfactory({ tab, item }: { tab?: string; item?: string }) {
  const { data: d, error, reload } = useLoad<Design>('/microfactory/design'), runs = useLoad<RunLine[]>('/microfactory/runs')
  return (
    <Page art="projects" title="Microfactory" about="A small sorting machine, so far only as a design and a simulated twin.">
      {!d ? error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the Microfactory" lines={6} /> : (
        <Tabs label="Microfactory" value={tab ?? ''} onChange={at} tabs={[
          { id: 'machine', label: 'Machine', content: <MachineTab id={item} design={d} runs={runs} /> },
          { id: 'faults', label: 'Fault tests', content: <Checks design={d} runs={runs} /> },
          { id: 'vision', label: 'Vision', content: <VisionLab /> },
          { id: 'design', label: 'Design', content: <DesignTab d={d} /> },
          { id: 'electronics', label: 'Electronics', content: <Reference name="microfactory" /> },
          { id: 'team', label: 'Agents', content: <Team name={d.name} /> },
          { id: 'runs', label: 'Runs', content: <History runs={runs} /> },
        ]} />)}
    </Page>
  )
}
