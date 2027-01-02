import { useState } from 'react'
import { call, TOKEN, useLoad, type Project } from '../../api'
import { Badge, Empty, Field, Loading, Panel, Problem, useAction, useNotify } from '../../ui'
import { Table } from '../Table'
import { Inputs, RunView } from './RunView'
import type { Analysis, Measure, Run } from './types'

type Profile = {
  name: string; volts: number; default_led: string; default_button: string
  pins: Record<string, { output: boolean; pullup: boolean }>; source: string; tool_source: string; limits: string
}
type Spec = { board: string; led_pin: string; button_pin: string; resistor_ohms: number }
type Finding = { id: string; name: string; status: string; severity: string; component: string
  evidence: string; reference: string; correction: string; verification: string }
type Preview = { spec: Spec; passed: boolean; checks: { name: string; passed: boolean }[]; estimated_ma: number
  findings?: Finding[]; wiring?: string[][]; files?: Record<string, string> }
type Design = { id: string; version: number; snapshot: Preview }
type SimulationPlan = { name: string; project_id: string; netlist: string; analysis: Analysis; measures: Measure[]; assumptions: string[] }

function StudioSimulation({ design }: { design: Design }) {
  const [plan, setPlan] = useState<SimulationPlan>()
  const [run, setRun] = useState<Run>()
  const action = useAction()
  const path = `/studio/designs/${encodeURIComponent(design.id)}/simulation`
  return <div className="mt-3 space-y-3">
    {!plan ? <button type="button" className="btn" disabled={action.busy} onClick={() => action.run(async () => setPlan(await call<SimulationPlan>(path)))}>Prepare DC simulation</button> : <>
      <h3 className="font-semibold">DC simulation plan</h3>
      <p className="text-dim">The model assumes a fixed LED voltage drop. The button and physical board are omitted.</p>
      <pre className="code max-h-48">{plan.netlist}</pre>
      <p className="text-xs text-dim">{plan.assumptions.join(' ')}</p>
      <button type="button" className="btn-main" disabled={action.busy} onClick={() => action.run(async () => setRun(await call<Run>(path, 'POST')))}>
        {action.busy ? 'Simulating…' : 'Run DC simulation'}
      </button>
    </>}
    <Problem>{action.error}</Problem>
    {run && <><Inputs run={run} /><RunView run={run} /><a className="link" href={`#/electronics/results/${encodeURIComponent(run.id)}`}>Open saved simulation</a></>}
  </div>
}

function Result({ result }: { result: Preview }) {
  return <div className="space-y-3">
    <Badge tone={result.passed ? 'accent' : 'bad'}>{result.passed ? 'Digital checks passed' : 'Checks failed'}</Badge>
    {result.findings ? <div className="space-y-1">{result.findings.map((f) => <details key={f.id} className="border-t border-line py-1">
      <summary>{f.status.replaceAll('_', ' ')} · {f.name}</summary>
      <p className="text-sm text-dim">{f.id} · {f.severity} · {f.component} · {f.verification}</p>
      <p className="text-sm">{f.evidence}</p>
      <p className="text-sm text-dim">Reference: {f.reference.startsWith('https://')
        ? <a className="link" href={f.reference}>Board documentation</a> : f.reference}</p>
      <p className="text-sm">{f.correction}</p>
    </details>)}</div> : <ul>{result.checks.map((c) => <li key={c.name}>{c.passed ? 'Pass' : 'Fail'} · {c.name}</li>)}</ul>}
    <p className="text-dim">Estimated LED current {result.estimated_ma} mA, assuming a 1.8 V forward drop.</p>
    {result.wiring && <Table caption="Connections" head={['From', 'To', 'Purpose']}
      rows={result.wiring.map(([a, b, c, d, e]) => [`${a} ${b}`, `${c} ${d}`, e])} />}
    {result.files?.['src/main.cpp'] && <details><summary>Firmware source</summary><pre className="overflow-auto">{result.files['src/main.cpp']}</pre></details>}
    <p className="text-xs text-dim">Compilation and physical behavior have not been verified. Review exact part ratings and pinouts before assembly.</p>
  </div>
}

function ProjectStudio({ id, profiles, designId }: { id: string; profiles: Record<string, Profile>; designId?: string }) {
  const [spec, setSpec] = useState<Spec>({ board: 'esp32dev', led_pin: profiles.esp32dev.default_led,
    button_pin: profiles.esp32dev.default_button, resistor_ohms: 330 })
  const [result, setResult] = useState<Preview>()
  const list = useLoad<Design[]>(`/studio/projects/${id}/designs`)
  const action = useAction(), say = useNotify()
  const change = (next: Spec) => { setSpec(next); setResult(undefined) }
  const preview = () => action.run(async () => setResult(await call<Preview>('/studio/preview', 'POST', spec)))
  const save = () => action.run(async () => {
    const design = await call<Design>(`/studio/projects/${id}/designs`, 'POST', spec)
    say(`Studio version ${design.version} saved`, 'good')
    await list.reload()
  })
  const download = (design: Design) => action.run(async () => {
    const r = await fetch(`/api/studio/designs/${design.id}/pack`, { headers: { Authorization: `Bearer ${localStorage.getItem(TOKEN) ?? ''}` } })
    if (!r.ok) throw new Error('Could not download the project pack.')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(await r.blob())
    a.download = `studio-v${design.version}.zip`
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
  })
  const profile = profiles[spec.board]
  return <div className="space-y-3">
    <Panel title="Button and LED reference" action={<span className="text-xs text-dim">Digital checks · no compiler run</span>}>
      <fieldset disabled={action.busy} className="grid gap-3 sm:grid-cols-2">
        <Field label="Board profile">
          <select value={spec.board} onChange={(e) => {
            const p = profiles[e.target.value]
            change({ ...spec, board: e.target.value, led_pin: p.default_led, button_pin: p.default_button })
          }}>{Object.entries(profiles).map(([key, p]) => <option key={key} value={key}>{p.name}</option>)}</select>
        </Field>
        <p className="self-end text-sm text-dim">{profile.limits} <a className="link" href={profile.source}>Board documentation</a></p>
        {(['led_pin', 'button_pin'] as const).map((field) => <Field key={field} label={field === 'led_pin' ? 'LED pin' : 'Button pin'}>
          <select value={spec[field]} onChange={(e) => change({ ...spec, [field]: e.target.value })}>
            {Object.keys(profile.pins).map((pin) => <option key={pin} value={pin}>{pin}</option>)}
          </select>
        </Field>)}
        <Field label="Series resistor (ohms)">
          <input type="number" min={100} max={10000} value={spec.resistor_ohms}
            onChange={(e) => change({ ...spec, resistor_ohms: Number(e.target.value) })} />
        </Field>
        <div className="flex items-end"><button type="button" className="btn-main" disabled={action.busy} onClick={preview}>{action.busy ? 'Checking…' : 'Check design'}</button></div>
      </fieldset>
      {result && <div className="mt-4 space-y-3 border-t border-line pt-4"><Result result={result} />
        {result.passed && <button type="button" className="btn-main" disabled={action.busy} onClick={save}>Save project version</button>}
      </div>}
      <Problem>{action.error}</Problem>
    </Panel>
    <Panel title="Saved versions" action={<span className="text-xs text-dim">Generated references</span>}>
      <Problem retry={() => void list.reload()}>{list.error}</Problem>
      {!list.data && !list.error && <Loading what="Loading versions" />}
      {list.data?.length === 0 && <Empty>No studio designs saved for this project.</Empty>}
      {list.data?.map((d) => <details key={d.id} open={d.id === designId || undefined} className="border-t border-line py-2.5">
        <summary>Version {d.version} · {profiles[d.snapshot.spec.board]?.name ?? d.snapshot.spec.board}</summary>
        <Result result={d.snapshot} />
        <button type="button" className="btn mt-2" disabled={action.busy} onClick={() => download(d)}>Download project pack</button>
        <StudioSimulation design={d} />
      </details>)}
    </Panel>
  </div>
}

function StudioHome({ initialProject = '', designId }: { initialProject?: string; designId?: string }) {
  const profiles = useLoad<Record<string, Profile>>('/studio/profiles')
  const projects = useLoad<Project[]>('/projects?archived=false')
  const [id, setId] = useState(initialProject)
  return <div className="space-y-3">
    <Panel title="Embedded studio">
      <p className="mb-3 text-sm text-dim">Create a versioned digital reference design in an existing project. It is a starting point for review, not a validated physical design.</p>
      <Problem retry={() => { void profiles.reload(); void projects.reload() }}>{profiles.error ?? projects.error}</Problem>
      {projects.data && !projects.data.length && <Empty>Create a project first.</Empty>}
      {projects.data && !!projects.data.length && <label className="block">Project
        <select className="block" value={id} onChange={(e) => setId(e.target.value)}>
          <option value="">Choose a project</option>
          {projects.data.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
      </label>}
      {!profiles.data && !profiles.error && <Loading what="Loading board profiles" />}
    </Panel>
    {id && profiles.data?.esp32dev && <ProjectStudio key={id} id={id} profiles={profiles.data} designId={designId} />}
  </div>
}

function OpenStudioDesign({ id }: { id: string }) {
  const plan = useLoad<SimulationPlan>(`/studio/designs/${encodeURIComponent(id)}/simulation`)
  return plan.data ? <StudioHome key={id} initialProject={plan.data.project_id} designId={id} />
    : plan.error ? <Problem retry={plan.reload}>{plan.error}</Problem> : <Loading what="Loading saved design" />
}

export function Studio({ designId }: { designId?: string }) {
  return designId ? <OpenStudioDesign key={designId} id={designId} /> : <StudioHome />
}
