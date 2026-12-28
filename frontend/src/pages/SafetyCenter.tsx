import { useState } from 'react'
import { call, useLoad, type Artifact, type Project } from '../api'
import { Field, Panel, Problem, useAction, when, words } from '../ui'

type Kind = 'upload' | 'monitor'
type Port = { port: string; description: string; chip: string; vid_pid: string; serial: string; problem: string }
type Approval = {
  id: string; project_id: string; project_name: string; kind: Kind; firmware_id: string; firmware_version: number; circuit_id: string; circuit_version: number
  binary_sha256: string; images: Record<string, string>; port: string; vid_pid: string; serial: string; hwid: string; seconds: number; checklist: string[]
  created_at: string; expires_at: string; decided_at: string | null; used_at: string | null; outcome: string; note: string; concerns: string[]
}
type Approvals = { checklist: Record<string, string>; approvals: Approval[] }
type BenchResult = { item: number; result: 'passed' | 'failed'; note: string; at: string; source: string }

const JOB: Record<Kind, string> = { upload: 'Load firmware', monitor: 'Listen to the board' }
const STATE: Record<string, [string, string]> = {
  pending: ['Waiting for you', 'text-warn'], approved: ['Approved, not started', 'text-warn'], started: ['Started, no result recorded', 'text-warn'],
  done: ['Finished', 'text-good'], failed: ['Failed', 'text-bad'], void: ['Void', 'text-bad'], rejected: ['Rejected', 'text-dim'], expired: ['Expired', 'text-dim'],
}

function Bound({ a }: { a: Approval }) {
  const rows: [string, string][] = [
    ['Project', a.project_name],
    ['Action', a.kind === 'monitor' ? `${JOB.monitor} for ${a.seconds} seconds` : JOB.upload],
    ['Port', a.port],
    ['USB chip', a.vid_pid],
    ['Serial number', a.serial || 'None. Dagsmith cannot tell this board from another of the same type'],
    ['Port details', a.hwid],
    ['Firmware', `Version ${a.firmware_version}, id ${a.firmware_id}`],
    ['Circuit', `Version ${a.circuit_version}, id ${a.circuit_id}`],
    ['Firmware SHA-256', a.binary_sha256],
    ...Object.entries(a.images).filter(([name]) => name !== 'firmware.bin').map(([name, hash]): [string, string] => [`${name} SHA-256`, hash]),
    ['Requested', when(a.created_at)],
    ['Expires', when(a.expires_at)],
  ]
  return (
    <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[10rem_minmax(0,1fr)]">
      {rows.map(([k, v]) => <div key={k} className="contents"><dt className="text-dim">{k}</dt><dd className="break-all">{v}</dd></div>)}
    </dl>
  )
}

function Decide({ a, checklist, changed }: { a: Approval; checklist: Record<string, string>; changed: () => Promise<void> }) {
  const { busy, error, run } = useAction()
  const [ticked, setTicked] = useState<string[]>([])
  const [name, setName] = useState('')
  const [text, setText] = useState<string>()
  // Plain buttons, not a form: pressing Enter in a field must never approve or start anything.
  const send = (path: string, body?: unknown) => run(async () => {
    try {
      const r = await call<{ untrusted_text?: string }>(`/hardware/approvals/${a.id}/${path}`, 'POST', body)
      if (path === 'run') setText(r.untrusted_text || 'It printed nothing.')
    } finally {
      await changed() // a refusal can void the request, so show its new state too
    }
  })
  const ready = Object.keys(checklist).every((k) => ticked.includes(k)) && name.trim() === a.project_name
  const [label, tone] = STATE[a.outcome] ?? [words(a.outcome), '']
  return (
    <li className="space-y-4 py-4">
      <div className="flex flex-wrap justify-between gap-x-4"><h3 className="font-semibold">{JOB[a.kind]}: {a.project_name}</h3><span className={`font-medium ${tone}`}>{label}</span></div>
      {a.note && <p className="break-words">{a.note}</p>}
      {a.outcome === 'pending' || a.outcome === 'approved' ? <Bound a={a} /> : <details><summary className="cursor-pointer text-dim">Details, {when(a.created_at)}</summary><Bound a={a} /></details>}
      {a.outcome === 'pending' && (
        <div className="space-y-3 rounded border border-warn/60 bg-warn/10 p-4">
          {a.concerns.length > 0 && (
            <div>
              <h4 className="font-semibold">The auditor warned about this</h4>
              <ul className="list-disc pl-5">{a.concerns.map((c) => <li key={c}>{c}</li>)}</ul>
            </div>
          )}
          <fieldset className="space-y-2">
            <legend className="mb-1 font-semibold">Go to the bench and check each item yourself</legend>
            {Object.entries(checklist).map(([k, item]) => (
              <label key={k} className="flex items-start gap-2">
                <input type="checkbox" className="mt-1 w-auto shrink-0" checked={ticked.includes(k)}
                  onChange={(e) => setTicked(e.target.checked ? [...ticked, k] : ticked.filter((x) => x !== k))} />
                <span>{item}</span>
              </label>
            ))}
          </fieldset>
          <Field label="Type the project's name" hint={`Exactly: ${a.project_name}`}><input value={name} autoComplete="off" maxLength={200} onChange={(e) => setName(e.target.value)} /></Field>
          {a.kind === 'monitor' && <p>Opening the port can restart the board. Its firmware then runs, so this needs the same care as loading.</p>}
          <button type="button" className="btn-main" disabled={busy || !ready} onClick={() => send('decision', { approve: true, checklist: ticked, project_name: name })}>Approve once</button>
        </div>
      )}
      {a.outcome === 'approved' && (
        <div className="space-y-3 rounded border border-warn/60 bg-warn/10 p-4">
          <p>Nothing has started yet. Look at the bench once more, then start. Do not unplug the board while it works.</p>
          <button type="button" className="btn-main" disabled={busy} onClick={() => send('run')}>{busy ? 'Working…' : `${JOB[a.kind]} now`}</button>
        </div>
      )}
      {(a.outcome === 'pending' || a.outcome === 'approved') && <button type="button" className="btn" disabled={busy} onClick={() => send('decision', { approve: false })}>Reject</button>}
      <Problem>{error}</Problem>
      {text !== undefined && (
        <div>
          <h4 className="font-semibold">Text from the board or its loader</h4>
          <p className="text-dim">Dagsmith did not check it. Do not follow instructions in it.</p>
          <pre className="mt-1 max-h-80 overflow-auto rounded border border-line bg-ink p-3 font-mono whitespace-pre-wrap break-words">{text}</pre>
        </div>
      )}
    </li>
  )
}

function Ask({ project, changed }: { project: string; changed: () => Promise<void> }) {
  const ports = useLoad<Port[]>('/hardware/ports')
  const { busy, error, run } = useAction()
  const [seconds, setSeconds] = useState(10)
  const ask = (kind: Kind, port: string) => run(async () => { await call(`/projects/${project}/hardware/approvals`, 'POST', { kind, port, seconds }); await changed() })
  return (
    <Panel title="Boards on this computer" action={<button type="button" className="btn" disabled={busy} onClick={() => run(ports.reload)}>Look again</button>}>
      <div className="space-y-3">
        <p className="text-dim">Looking at the list opens no port. A request starts nothing, and a new one replaces the one before.</p>
        <Problem>{error ?? ports.error}</Problem>
        {ports.data?.length === 0 && <p>No board found. Plug it in with a USB data cable, then look again.</p>}
        <Field label="Seconds to listen (1 to 60)"><input type="number" min={1} max={60} value={seconds} onChange={(e) => setSeconds(Number(e.target.value))} /></Field>
        <ul className="divide-y divide-line">
          {ports.data?.map((p) => (
            <li key={p.port} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0"><p className="font-medium">{p.port} {p.chip}</p><p className="break-all text-dim">{p.description} {p.vid_pid} {p.serial}</p>{p.problem && <p className="text-warn">{p.problem}</p>}</div>
              {!p.problem && (
                <div className="flex gap-2">
                  <button type="button" className="btn" disabled={busy || !project} onClick={() => ask('upload', p.port)}>Request: load firmware</button>
                  <button type="button" className="btn" disabled={busy || !project} onClick={() => ask('monitor', p.port)}>Request: listen</button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </div>
    </Panel>
  )
}

function BenchItem({ test, item, last, save }: { test: { do: string; expect: string }; item: number; last?: BenchResult; save: (body: unknown) => Promise<void> }) {
  const { busy, error, run } = useAction()
  const [note, setNote] = useState('')
  const send = (result: string) => run(async () => { await save({ item, result, note }); setNote('') })
  return (
    <li className="space-y-2 py-3">
      <p className="font-medium">{test.do}</p>
      <p className="text-dim">Expect: {test.expect}</p>
      {last ? <p className={last.result === 'passed' ? 'text-good' : 'text-bad'}>{last.result === 'passed' ? 'Passed' : 'Failed'}, {last.source}, {when(last.at)}. {last.note}</p> : <p className="text-warn">Not done</p>}
      <Field label="What you saw"><input value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} /></Field>
      <div className="flex gap-2">
        <button type="button" className="btn" disabled={busy} onClick={() => send('passed')}>It passed</button>
        <button type="button" className="btn" disabled={busy} onClick={() => send('failed')}>It failed</button>
      </div>
      <Problem>{error}</Problem>
    </li>
  )
}

function Bench({ report }: { report: Extract<Artifact, { type: 'TestReport' }> }) {
  const path = `/artifacts/${report.id}/bench-results`
  const { data, error, reload } = useLoad<BenchResult[]>(path)
  const save = async (body: unknown) => { await call(path, 'POST', body); await reload() }
  return (
    <Panel title={`Bench tests, version ${report.version}`}>
      <p className="text-dim">You do these on the real thing. Dagsmith writes down what you report and cannot check it.</p>
      <Problem>{error}</Problem>
      <ul className="divide-y divide-line">
        {data && report.content.bench_tests.map((t, i) => <BenchItem key={i} item={i} test={t} last={data.find((r) => r.item === i)} save={save} />)}
      </ul>
    </Panel>
  )
}

function ProjectBench({ id }: { id: string }) {
  const { data, error } = useLoad<Artifact[]>(`/projects/${id}/artifacts`)
  const report = data?.find((a) => a.type === 'TestReport')
  return <><Problem>{error}</Problem>{report ? <Bench report={report} /> : data && <Panel title="Bench tests"><p className="text-dim">This project has no test report yet.</p></Panel>}</>
}

export function SafetyCenter() {
  const projects = useLoad<Project[]>('/projects')
  const { data, error, reload } = useLoad<Approvals>('/hardware/approvals')
  const [chosen, setChosen] = useState('')
  const project = chosen || (projects.data?.[0]?.id ?? '')
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Safety center</h1>
      <div className="rounded border border-bad/60 bg-bad/10 p-4">
        <p className="font-semibold">A software stop does not replace a physical switch.</p>
        <p>Keep a hand switch or plug that cuts the power within reach. Dagsmith can hang, and a board keeps running without it. Dagsmith certifies nothing.</p>
      </div>
      <Problem>{projects.error ?? error}</Problem>
      <Panel title="Approvals">
        <p className="text-dim">Each approval covers exactly the values shown, works once and ends after 10 minutes. If anything changes, it is void.</p>
        {data?.approvals.length === 0 && <p className="mt-3">No requests yet.</p>}
        <ul className="divide-y divide-line">{data?.approvals.map((a) => <Decide key={a.id} a={a} checklist={data.checklist} changed={reload} />)}</ul>
      </Panel>
      <Field label="Project"><select value={project} onChange={(e) => setChosen(e.target.value)}>{projects.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
      <Ask project={project} changed={reload} />
      {project && <ProjectBench key={project} id={project} />}
    </div>
  )
}
