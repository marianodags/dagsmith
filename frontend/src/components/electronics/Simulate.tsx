import { useEffect, useId, useRef } from 'react'
import { ExamplePhotos } from './Photo'
import { Symbol } from './Symbol'
import { call, useLoad } from '../../api'
import { Empty, Field, List, Loading, Panel, Problem, useAction, words } from '../../ui'
import { useWork } from '../../work'
import { ANALYSIS, blank, Fields, measureSpecs, pack, unpack, type Texts } from './forms'
import { KINDS, RunView } from './RunView'
import { Inspector, Schematic, type Pick } from './Schematic'
import type { Analysis, Example, Kind, Measure, Parsed, Run } from './types'
import { read } from './units'

type Vary = { kind: '' | 'sweep' | 'tolerance' | 'monte_carlo'; part: string; values: string; count: string; seed: string; percents: Texts }
/** One circuit on the bench of this page. The page keeps it, so a look at another tab does not lose it. */
export type Draft = {
  name: string; netlist: string; kind: Kind; settings: Texts; measures: Texts[]; simulator: string; vary: Vary
  example?: Example; project?: string; parsed: Parsed; drawn: string; pick?: Pick; run?: Run; ran?: string
}
type Start = { name: string; netlist: string; analysis?: Analysis; measures?: Measure[]; example?: Example; project?: string }
type Set = (change: (d?: Draft) => Draft | undefined) => void

const parse = (netlist: string) => call<Parsed>('/electronics/parse', 'POST', { netlist })
/** Everything a run depends on. When it changes, the results on the screen are old. */
const sign = (d: Draft) => JSON.stringify([d.netlist, d.kind, d.settings, d.measures, d.vary, d.simulator])

async function begin(s: Start): Promise<Draft> {
  const parsed = await parse(s.netlist), kind = s.analysis?.kind ?? 'op'
  return {
    ...s, parsed, drawn: s.netlist, kind, settings: s.analysis ? unpack(ANALYSIS[kind], s.analysis) : {},
    measures: (s.measures ?? []).map((m) => unpack(measureSpecs(kind, String(m.kind)), m)), simulator: 'ngspice', vary: { kind: '', part: '', values: '', count: '50', seed: '1', percents: {} },
  }
}

const percent = (d: Draft) => {
  const found = Object.entries(d.vary.percents).filter(([ref, t]) => t.trim() && d.parsed.components.some((c) => c.ref === ref)).map(([ref, t]): [string, number] => {
    const n = Number(t)
    if (!(n > 0 && n <= 50)) throw new Error(`Tolerance of ${ref}: write a percentage above 0 and up to 50.`)
    return [ref, n]
  })
  if (!found.length) throw new Error('Give at least one part a tolerance.')
  return Object.fromEntries(found)
}
function variation(d: Draft) {
  const { kind, part, values, count, seed } = d.vary
  if (!kind) return null
  if (kind === 'sweep') {
    if (!part) throw new Error('Choose the part to change.')
    const list = values.split(/[\s,;]+/).filter(Boolean).map((t) => { const n = read(t); if (n === undefined) throw new Error(`Values of ${part}: "${t}" is not a number. Write it like 10k or 4.7u.`); return n })
    if (!list.length) throw new Error(`Write at least one value for ${part}.`)
    return { kind, part, values: list }
  }
  if (kind === 'tolerance') return { kind, percents: percent(d) }
  if (!/^\d+$/.test(count.trim()) || !/^\d+$/.test(seed.trim())) throw new Error('Runs and seed must be whole numbers.')
  return { kind, percents: percent(d), count: Number(count), seed: Number(seed) }
}
/** What is sent. Throws in plain words when a field is wrong. */
export const body = (d: Draft) => ({
  name: d.name.trim() || d.parsed.title || 'Circuit', netlist: d.netlist, analysis: { kind: d.kind, ...pack(ANALYSIS[d.kind], d.settings) },
  measures: d.measures.map((m) => pack(measureSpecs(d.kind, m.kind), m)), simulator: d.simulator,
  variation: variation(d), ...(d.project && { project_id: d.project }), ...(d.example?.netlist === d.netlist && { example: d.example.id }),
})

function Opening({ open }: { open: (d: Draft) => void }) {
  const { data, error, reload } = useLoad<Example[]>('/electronics/examples')
  const { projects } = useWork()
  const action = useAction()
  const load = (work: () => Promise<Start>) => action.run(async () => open(await begin(await work())))
  return (
    <div className="space-y-5">
      <Problem>{action.error}</Problem>
      <Panel title="Start with a circuit that has a known answer">
        <p className="mb-3 text-dim">Choose one, then press Run. The simulator's result is compared with the value from the formula. The photos show the kind of part, not an exact one.</p>
        <Problem retry={reload}>{error}</Problem>
        {!data ? !error && <Loading what="Loading the examples" lines={4} /> : !data.length ? <Empty>No example is installed.</Empty> : (
          <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,15rem),1fr))] gap-3">{data.map((e) => (
            <li key={e.id}><button type="button" disabled={action.busy} className="card group flex h-full w-full flex-col text-left hover:border-accent/60 hover:bg-raised/60" onClick={() => load(async () => ({ ...e, example: e }))}>
              <ExamplePhotos id={e.id} /><Symbol id={e.id} /><span className="label block">{words(e.group)}</span><span className="block font-display text-base font-semibold">{e.name}</span><span className="block text-dim">{e.what}</span></button></li>
          ))}</ul>)}
      </Panel>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Panel title="Or paste a netlist">
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); const netlist = String(new FormData(e.currentTarget).get('netlist')); void load(async () => ({ name: '', netlist })) }}>
            <Field label="SPICE netlist" hint="The first line is the title. Choose the analysis in the next step."><textarea name="netlist" required rows={7} spellCheck={false} className="font-mono text-xs" placeholder={'Divider\nV1 in 0 5\nR1 in out 10k\nR2 out 0 10k\n.end'} /></Field>
            <button className="btn" disabled={action.busy}>{action.busy ? 'Reading…' : 'Read this netlist'}</button>
          </form>
        </Panel>
        <Panel title="Or take a project's pump switch">
          {!projects ? <Loading what="Loading the projects" lines={2} /> : !projects.length ? <p className="text-dim">There is no project yet.</p> : (
            <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); const project = String(new FormData(e.currentTarget).get('project')); void load(async () => ({ ...await call<Start>(`/electronics/projects/${encodeURIComponent(project)}/pump-switch`), project })) }}>
              <Field label="Project" hint="Only a project with a circuit that switches a pump has one."><select name="project">{projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
              <button className="btn" disabled={action.busy}>{action.busy ? 'Loading…' : 'Load its pump switch'}</button>
            </form>
          )}
        </Panel>
      </div>
    </div>
  )
}

const VARY: [Vary['kind'], string][] = [['', 'No, one run'], ['sweep', 'Try several values of one part'], ['tolerance', 'Corners of the tolerances'], ['monte_carlo', 'Monte Carlo (random values)']]
function Varying({ d, set }: { d: Draft; set: (v: Partial<Vary>) => void }) {
  const v = d.vary, parts = d.parsed.components.filter((c) => /^[RCLVI]/i.test(c.ref))
  return (
    <div className="space-y-3">
      <Field label="Change part values?"><select value={v.kind} onChange={(e) => set({ kind: e.target.value as Vary['kind'] })}>{VARY.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></Field>
      {v.kind === 'sweep' && <><Field label="Part"><select value={v.part} onChange={(e) => set({ part: e.target.value })}><option value="">Choose a part</option>{parts.map((c) => <option key={c.ref} value={c.ref}>{c.ref}, {c.value}</option>)}</select></Field>
        <Field label="Values" hint="Put a comma between them, for example 1k, 4.7k, 10k"><input value={v.values} onChange={(e) => set({ values: e.target.value })} className="font-mono" /></Field></>}
      {(v.kind === 'tolerance' || v.kind === 'monte_carlo') && <fieldset><legend className="mb-1 font-medium">Tolerance in percent</legend><div className="grid grid-cols-2 gap-2">{parts.map((c) => (
        <label key={c.ref} className="flex items-center gap-2"><span className="w-12 shrink-0 truncate font-mono text-xs">{c.ref}</span><input inputMode="decimal" aria-label={`Tolerance of ${c.ref} in percent`} value={v.percents[c.ref] ?? ''} onChange={(e) => set({ percents: { ...v.percents, [c.ref]: e.target.value } })} /></label>
      ))}</div></fieldset>}
      {v.kind === 'monte_carlo' && <div className="grid grid-cols-2 gap-3"><Field label="Runs"><input inputMode="numeric" value={v.count} onChange={(e) => set({ count: e.target.value })} /></Field><Field label="Seed" hint="The same seed gives the same values."><input inputMode="numeric" value={v.seed} onChange={(e) => set({ seed: e.target.value })} /></Field></div>}
    </div>
  )
}

export function Simulate({ draft: d, set }: { draft?: Draft; set: Set }) {
  const ids = useId(), action = useAction(), reading = useAction(), result = useRef<HTMLDivElement>(null)
  const seen = useRef(d?.run?.id)
  useEffect(() => { if (d?.run && d.run.id !== seen.current) { seen.current = d.run.id; result.current?.scrollIntoView?.({ block: 'start' }) } }, [d?.run])
  if (!d) return <Opening open={(made) => set(() => made)} />
  const put = (more: Partial<Draft>) => set((now) => now && { ...now, ...more })
  const lists = { sources: `${ids}-sources`, signals: `${ids}-signals` }, changed = d.netlist !== d.drawn, old = d.ran !== undefined && d.ran !== sign(d)
  const go = () => action.run(async () => { const mine = sign(d), run = await call<Run>('/electronics/runs', 'POST', body(d)); put({ run, ran: mine }) })
  const draw = () => reading.run(async () => { const parsed = await parse(d.netlist); put({ parsed, drawn: d.netlist, pick: undefined }) })
  const measure = (i: number, texts: Texts) => put({ measures: d.measures.map((m, j) => (j === i ? texts : m)) })
  return (
    <div className="space-y-5">
      <datalist id={lists.sources}>{d.parsed.components.filter((c) => /^[VI]/.test(c.ref)).map((c) => <option key={c.ref} value={c.ref} />)}</datalist><datalist id={lists.signals}>{d.parsed.nets.filter((n) => n.name !== d.parsed.ground).map((n) => <option key={n.name} value={`v(${n.name})`} />)}{d.parsed.components.filter((c) => /^[VL]/.test(c.ref)).map((c) => <option key={c.ref} value={`i(${c.ref})`} />)}</datalist>
      <div className="flex flex-wrap items-start justify-between gap-3"><div className="min-w-0"><h2 className="break-words text-lg">{d.name || d.parsed.title || 'Your netlist'}</h2>{d.example && <p className="text-dim">{d.example.what}</p>}</div><button type="button" className="btn" disabled={action.busy} onClick={() => set(() => undefined)}>Choose another circuit</button></div>
      <div className="grid items-start gap-5 md:grid-cols-[18rem_minmax(0,1fr)] 2xl:grid-cols-[20rem_minmax(0,1fr)_19rem]">
        <Panel title="Settings">
          <div className="space-y-4">
            <Field label="Analysis"><select value={d.kind} onChange={(e) => { const kind = e.target.value as Kind; put({ kind, settings: blank(ANALYSIS[kind]), measures: [] }) /* the old places and expected values do not fit another axis */ }}>{Object.entries(KINDS).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></Field>
            {ANALYSIS[d.kind].length > 0 && <Fields specs={ANALYSIS[d.kind]} texts={d.settings} set={(settings) => put({ settings })} lists={lists} />}
            <details><summary className="font-semibold">Measurements ({d.measures.length})</summary>
              <ul className="mt-2 space-y-3">{d.measures.map((m, i) => <li key={i} className="space-y-2 border-l-2 border-line pl-3"><Fields specs={measureSpecs(d.kind, m.kind)} texts={m} set={(t) => measure(i, t)} lists={lists} />
                <button type="button" className="btn-quiet" aria-label={`Remove measurement ${m.name || i + 1}`} onClick={() => put({ measures: d.measures.filter((_, j) => j !== i) })}>Remove</button></li>)}</ul>
              <button type="button" className="btn mt-2" onClick={() => put({ measures: [...d.measures, blank(measureSpecs(d.kind, 'at'))] })}>Add a measurement</button></details>
            <details><summary className="font-semibold">Part values that change{d.vary.kind && ', on'}</summary><div className="mt-2"><Varying d={d} set={(v) => put({ vary: { ...d.vary, ...v } })} /></div></details>
            <details><summary className="font-semibold">Simulator</summary><div className="mt-2"><Field label="Program" hint="One that is not installed here refuses the run and says so."><select value={d.simulator} onChange={(e) => put({ simulator: e.target.value })}><option value="ngspice">ngspice</option><option value="ltspice">LTspice</option><option value="qspice">QSPICE</option></select></Field></div></details>
            <details open={changed || undefined}><summary className="font-semibold">Netlist</summary><div className="mt-2 space-y-2"><textarea aria-label="Netlist" rows={12} spellCheck={false} wrap="off" className="font-mono text-xs" value={d.netlist} onChange={(e) => put({ netlist: e.target.value })} />
              {changed && <button type="button" className="btn" disabled={reading.busy} onClick={draw}>{reading.busy ? 'Reading…' : 'Read the changed netlist'}</button>}<Problem>{reading.error}</Problem></div></details>
          </div>
        </Panel>
        <Panel title="Circuit">{d.parsed.components.length ? <Schematic parsed={d.parsed} pick={d.pick} onPick={(pick) => put({ pick })} /> : <Empty>The netlist has no parts.</Empty>}</Panel>
        <Panel title="Chosen part or net" className="md:col-span-2 2xl:col-span-1"><div aria-live="polite"><Inspector netlist={d.drawn} parsed={d.parsed} pick={d.pick} onPick={(pick) => put({ pick })} /></div>
          <div className="mt-4 empty:hidden"><List title="Take care with this circuit" tone="text-warn" items={d.parsed.warnings ?? []} /></div></Panel>
      </div>
      <div className="flex flex-wrap items-center gap-3"><button type="button" className="btn-main" disabled={action.busy || changed} onClick={go}>{action.busy ? 'Simulating…' : 'Run'}</button>
        {changed ? <span className="text-warn">The netlist changed. Read it again before you run it.</span> : d.example && d.example.netlist !== d.netlist && <span className="text-warn">You changed the example. Its expected values may not be right any more.</span>}</div>
      <Problem>{action.error}</Problem>
      <div ref={result} aria-live="polite">{action.busy ? <Panel title="Result"><Loading what="The simulator is working" lines={5} /></Panel> : d.run && (
        <Panel title="Result">{old && <p className="mb-3 text-warn">You changed the settings after this run. Run it again to see their result.</p>}<RunView run={d.run} formula={d.run.example && d.run.example === d.example?.id ? d.example.formula : undefined} pick={d.pick} parsed={d.parsed} /></Panel>)}</div>
    </div>
  )
}
