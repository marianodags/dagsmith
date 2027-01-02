import { useState } from 'react'
import { call, useLoad } from '../../api'
import { Empty, Field, Loading, Panel, Problem, useAction, when } from '../../ui'
import { useWork } from '../../work'
import { Table } from '../Table'
import { Inputs, KINDS, RunBadge, RunView, STATUS, traces } from './RunView'
import type { Comparison, Example, Run, RunLine } from './types'
import { eng } from './units'
import { Waves } from './Waves'

const start = <a className="btn" href="#/electronics/simulate">Simulate a circuit</a>
const LIMIT = 200
const Projects = ({ value, onChange }: { value: string; onChange: (id: string) => void }) => {
  const { projects } = useWork()
  return <Field label="Project"><select value={value} onChange={(e) => onChange(e.target.value)}><option value="">All runs</option>{projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
}

function One({ id }: { id: string }) {
  const { data: run, error, reload } = useLoad<Run>(`/electronics/runs/${encodeURIComponent(id)}`)
  const examples = useLoad<Example[]>('/electronics/examples')
  if (!run) return error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the run" lines={6} />
  const design = run.assumptions?.map((a) => /^Source: Studio design ([a-zA-Z0-9_-]+), version /.exec(a)?.[1]).find(Boolean)
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3"><a className="btn-quiet" href="#/electronics/results">Back to all runs</a><h2>{run.name}</h2></div>
      {design && <a className="link" href={`#/electronics/studio/${encodeURIComponent(design)}`}>Open source Studio design</a>}
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <Panel title="What went in"><Inputs run={run} /></Panel>
        <Panel title="What came out"><RunView run={run} formula={examples.data?.find((e) => e.id === run.example)?.formula} action={<a className="btn" href={`#/electronics/compare/${encodeURIComponent(run.id)}`}>Compare</a>} /></Panel>
      </div>
    </div>
  )
}

function All() {
  const [project, setProject] = useState(''), [status, setStatus] = useState('')
  const { data, error, reload } = useLoad<RunLine[]>(`/electronics/runs?${project && `project_id=${encodeURIComponent(project)}&`}limit=${LIMIT}`)
  const { projects } = useWork()
  const seen = data?.filter((r) => !status || r.status === status)
  return (
    <Panel title="Runs">
      <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:max-w-2xl"><Projects value={project} onChange={setProject} />
        <Field label="Status"><select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Every status</option>{Object.entries(STATUS).map(([id, [text]]) => <option key={id} value={id}>{text}</option>)}</select></Field></div>
      <Problem retry={reload}>{error}</Problem>
      {!seen ? !error && <Loading what="Loading the runs" lines={5} /> : !seen.length ? <Empty action={!data!.length && start}>{data!.length ? 'No run has this status.' : 'No run is kept here yet.'}</Empty> : (
        <><Table caption="" head={['Name', 'Status', 'Analysis', 'Simulator', 'Agrees', 'Project', 'When']} rows={seen.map((r) => {
          const checked = r.measurements?.filter((m) => m.result !== 'info') ?? []
          return [<a className="link" href={`#/electronics/results/${encodeURIComponent(r.id)}`}>{r.name}</a>, <RunBadge status={r.status} />, KINDS[r.analysis?.kind] ?? '', `${r.simulator} ${r.version}`,
            r.status === 'ran' && checked.length ? `${checked.filter((m) => m.result === 'pass').length} of ${checked.length}` : <span className="text-dim">Not compared</span>, projects?.find((p) => p.id === r.project_id)?.name ?? '', when(r.at)]
        })} />{data!.length === LIMIT && <p className="mt-2 text-dim">The newest {LIMIT} runs are shown.</p>}</>
      )}
    </Panel>
  )
}

export const History = ({ id }: { id?: string }) => (id ? <One key={id} id={id} /> : <All />)

type Pair = { a: Run; b: Run; made: Comparison }

export function Compare({ first = '' }: { first?: string }) {
  const { data, error, reload } = useLoad<RunLine[]>(`/electronics/runs?limit=${LIMIT}`)
  const [a, setA] = useState(first), [b, setB] = useState('')
  const [pair, setPair] = useState<Pair>()
  const action = useAction()
  if (!data) return error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the runs" lines={4} />
  const usable = data.filter((r) => r.status === 'ran')
  if (usable.length < 2) return <Empty action={start}>Two runs with a result are needed to compare. There {usable.length === 1 ? 'is one' : 'is none'} so far.</Empty>
  const go = action.submit(async () => {
    setPair(undefined)
    const [made, x, y] = await Promise.all([call<Comparison>('/electronics/compare', 'POST', { a, b }), call<Run>(`/electronics/runs/${encodeURIComponent(a)}`), call<Run>(`/electronics/runs/${encodeURIComponent(b)}`)])
    setPair({ made, a: x, b: y })
  })
  const choose = (label: string, value: string, set: (id: string) => void) => (
    <Field label={label}><select required value={value} onChange={(e) => { set(e.target.value); setPair(undefined) }}><option value="">Choose a run</option>{usable.map((r) => <option key={r.id} value={r.id}>{r.name}, {r.simulator} {r.version}, {when(r.at)}</option>)}</select></Field>
  )
  const wa = pair?.a.waveforms, wb = pair?.b.waveforms, fits = wa && wb && wa.x.unit === wb.x.unit && wa.x.values.length > 1 && wb.x.values.length > 1
  return (
    <div className="space-y-5">
      <Panel title="Two runs"><form onSubmit={go} className="grid items-end gap-3 lg:grid-cols-[1fr_1fr_auto]">{choose('Run A', a, setA)}{choose('Run B', b, setB)}<button className="btn-main" disabled={action.busy || !a || !b || a === b}>{action.busy ? 'Comparing…' : 'Compare'}</button></form>
        {a && a === b && <p className="mt-2 text-warn">Choose two different runs.</p>}<div className="mt-3 empty:hidden"><Problem>{action.error}</Problem></div></Panel>
      {action.busy && <Loading what="Comparing the runs" />}
      {pair && <Panel title="Difference"><div className="space-y-5">
        <p>{pair.made.same_netlist ? 'Both runs used the same netlist.' : 'The netlists are different.'} {pair.made.same_simulator ? 'Both used the same simulator.' : 'The simulators are different.'} <span className="text-dim">Both are simulations. That they agree does not prove the real circuit.</span></p>
        {pair.made.notes?.length > 0 && <ul aria-label="Notes" className="list-disc space-y-1 break-words pl-5">{pair.made.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
        {pair.made.rows.length ? <Table caption="" head={['Name', 'A', 'B', 'Difference']} rows={pair.made.rows.map((r) => [r.name, eng(r.a, r.unit, 5), eng(r.b, r.unit, 5), typeof r.difference_percent === 'number' ? `${+r.difference_percent.toPrecision(3)} %` : <span className="text-dim">Not known</span>])} /> : <p className="text-dim">The runs have no measurement in common.</p>}
        {fits ? <Waves key={pair.a.id + pair.b.id} title="Both runs" traces={[...traces(wa.x.values, wa.y, 'A: ', 3, wa.reduced ?? null), ...traces(wb.x.values, wb.y, 'B: ', 3, wb.reduced ?? null)]} xName={wa.x.name} xUnit={wa.x.unit} frequency={[pair.a, pair.b].every((r) => r.analysis.kind === 'ac' || r.analysis.kind === 'noise')} />
          : <p className="text-dim">The waveforms do not share an axis, so they are not drawn together.</p>}
      </div></Panel>}
    </div>
  )
}
