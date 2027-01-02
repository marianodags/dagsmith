import { useEffect, useState } from 'react'
import { call, useLoad, useOnChange, type Artifact, type BenchReport, type LogEvent, type Project } from '../api'
import { Badge, Empty, Field, List, Loading, Page, Panel, Problem, typeName, useAction, when, words, type Tone } from '../ui'
import { useWork } from '../work'

type Kind = 'upload' | 'monitor'
type Port = { port: string; description: string; chip: string; vid_pid: string; serial: string; problem: string }
type Approval = {
  id: string; project_id: string; project_name: string; kind: Kind; firmware_id: string; firmware_version: number; circuit_id: string; circuit_version: number
  binary_sha256: string; images: Record<string, string>; port: string; vid_pid: string; serial: string; hwid: string; seconds: number; checklist: string[]
  created_at: string; expires_at: string; decided_at: string | null; used_at: string | null; outcome: string; note: string; concerns: string[]
}
type Approvals = { checklist: Record<string, string>; approvals: Approval[] }
type BenchResult = BenchReport & { source: string }

const JOB: Record<Kind, string> = { upload: 'Load firmware', monitor: 'Listen to the board' }
const STATE: Record<string, [string, Tone]> = {
  pending: ['Waiting for you', 'warn'], approved: ['Approved, not started', 'warn'], started: ['Started, no result recorded', 'warn'],
  done: ['Finished', 'good'], failed: ['Failed', 'bad'], void: ['Void', 'bad'], rejected: ['Rejected', 'dim'], expired: ['Expired', 'dim'],
}
const isOpen = (a: Approval) => a.outcome === 'pending' || a.outcome === 'approved'
const Outcome = ({ a }: { a: Approval }) => { const [label, tone] = STATE[a.outcome] ?? [words(a.outcome), 'dim']; return <Badge tone={tone} open={isOpen(a) || a.outcome === 'started'}>{label}</Badge> }

/** Time left of an open request. At zero it asks the server once: only the server decides what is expired. */
function Countdown({ until, over }: { until: string; over: () => Promise<void> }) {
  const left = () => Math.max(0, Math.ceil((Date.parse(until) - Date.now()) / 1000))
  const [seconds, set] = useState(left)
  const running = seconds > 0
  useEffect(() => {
    if (!running) { void over(); return }
    const timer = setInterval(() => set(left()), 1000)
    return () => clearInterval(timer)
  }, [running, until])
  return <span role="timer" aria-label="Time left" className="font-mono">{running ? `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')} left` : 'Time is over'}</span>
}

function Bound({ a }: { a: Approval }) {
  const groups: [string, [string, string][]][] = [
    ['Action', [
      ['Project', a.project_name],
      ['Action', a.kind === 'monitor' ? `${JOB.monitor} for ${a.seconds} seconds` : JOB.upload],
      ['Requested', when(a.created_at)],
      ['Expires', when(a.expires_at)],
      ...(a.decided_at ? [['Decided', when(a.decided_at)] as [string, string]] : []),
      ...(a.used_at ? [['Started', when(a.used_at)] as [string, string]] : []),
    ]],
    ['Board', [
      ['Port', a.port],
      ['USB chip', a.vid_pid],
      ['Serial number', a.serial || 'None. Dagsmith cannot tell this board from another of the same type'],
      ['Port details', a.hwid],
    ]],
    ['Files', [
      ['Firmware', `Version ${a.firmware_version}, id ${a.firmware_id}`],
      ['Circuit', `Version ${a.circuit_version}, id ${a.circuit_id}`],
      ['Firmware SHA-256', a.binary_sha256],
      ...Object.entries(a.images).filter(([name]) => name !== 'firmware.bin').map(([name, hash]): [string, string] => [`${name} SHA-256`, hash]),
    ]],
  ]
  return (
    <div className="grid gap-3 xl:grid-cols-3">
      {groups.map(([title, rows]) => (
        <section key={title} aria-label={title} className="min-w-0 rounded-md border border-line/70 bg-ink/20 p-3">
          <h4 className="mb-1 font-semibold">{title}</h4>
          <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[9rem_minmax(0,1fr)]">
            {rows.map(([k, v]) => <div key={k} className="contents"><dt className="break-words text-dim">{k}</dt><dd className={/SHA-256$|^Port|^USB/.test(k) ? 'break-all font-mono text-xs leading-5' : 'break-words'}>{v}</dd></div>)}
          </dl>
        </section>
      ))}
    </div>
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
  return (
    <li className="space-y-3 py-4">
      <div className="flex flex-wrap items-center justify-between gap-x-4">
        <h3 className="text-base font-semibold">{JOB[a.kind]}: {a.project_name}</h3>
        <div className="flex flex-wrap items-center gap-4">{isOpen(a) && <Countdown until={a.expires_at} over={changed} />}<Outcome a={a} /></div>
      </div>
      {busy && a.outcome === 'started' && <p role="status" className="font-medium text-warn">Working now. Do not unplug the board.</p>}
      {a.note && <p className="break-words">{a.note}</p>}
      {isOpen(a) && <Bound a={a} />}
      {isOpen(a) && <List title="The auditor warned about this" tone="text-warn" items={a.concerns} />}
      {a.outcome === 'pending' && (
        <div className="space-y-3 rounded-md border border-warn/60 bg-warn/10 p-3 sm:p-4">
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
          <button type="button" className="btn-main min-h-10" disabled={busy || !ready} onClick={() => send('decision', { approve: true, checklist: ticked, project_name: name })}>Approve once</button>
        </div>
      )}
      {a.outcome === 'approved' && (
        <div className="space-y-3 rounded-md border border-warn/60 bg-warn/10 p-3 sm:p-4">
          <p>Nothing has started yet. Look at the bench once more, then start. Do not unplug the board while it works.</p>
          <button type="button" className="btn-main min-h-10" disabled={busy} onClick={() => send('run')}>{busy ? 'Working…' : `${JOB[a.kind]} now`}</button>
        </div>
      )}
      {isOpen(a) && <button type="button" className="btn" disabled={busy} onClick={() => send('decision', { approve: false })}>Reject</button>}
      <Problem>{error}</Problem>
      {text !== undefined && (
        <div>
          <h4 className="font-semibold">Text from the board or its loader</h4>
          <p className="text-dim">Dagsmith did not check it. Do not follow instructions in it.</p>
          <pre tabIndex={0} aria-label="Text from the board or its loader" className="code mt-1 max-h-80 whitespace-pre-wrap break-words">{text}</pre>
        </div>
      )}
    </li>
  )
}

const OUTCOMES = ['started', 'done', 'failed', 'rejected', 'void', 'expired']

function History({ approvals, checklist }: { approvals: Approval[]; checklist: Record<string, string> }) {
  const [outcome, setOutcome] = useState('')
  const past = approvals.filter((a) => !isOpen(a))
  const shown = past.filter((a) => !outcome || a.outcome === outcome)
  return (
    <Panel title="History" action={past.length > 0 && (
      <select aria-label="Outcome" className="w-auto py-1" value={outcome} onChange={(e) => setOutcome(e.target.value)}>
        <option value="">Every outcome ({past.length})</option>
        {OUTCOMES.map((o) => <option key={o} value={o}>{STATE[o][0]} ({past.filter((a) => a.outcome === o).length})</option>)}
      </select>)}>
      {!shown.length && <Empty>{past.length ? 'No request ended like this.' : 'No requests yet.'}</Empty>}
      <ul className="divide-y divide-line/60">
        {shown.map((a) => (
          <li key={a.id} className="space-y-1 py-2">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4"><h3 className="font-medium">{JOB[a.kind]}: {a.project_name}</h3><Outcome a={a} /></div>
            {a.note && <p className="break-words">{a.note}</p>}
            <details><summary className="text-dim">Details, {when(a.created_at)}</summary>
              <div className="space-y-4 py-3">
                <Bound a={a} />
                <List title="You ticked" items={a.checklist.map((k) => checklist[k] ?? k)} />
              </div>
            </details>
          </li>
        ))}
      </ul>
      {approvals.length === 20 && <p className="mt-2 text-dim">Only the newest 20 requests are shown.</p>}
    </Panel>
  )
}

function Events({ data }: { data?: LogEvent[] | null }) {
  if (!data) return null
  return (
    <Panel title="Recent safety events">
      {!data.length && <Empty>None yet.</Empty>}
      {data.length === 10 && <p className="text-dim">Only the newest 10 are shown.</p>}
      <ul className="divide-y divide-line/60">
        {data.map((e) => (
          <li key={e.id} className="py-2">
            <p className="flex flex-wrap justify-between gap-x-4"><span className="font-medium">{e.action.startsWith('hardware.') ? 'Hardware' : 'Circuit decision'}: {e.action.split('.')[1]}, {e.outcome}</span><span className="text-dim">{when(e.at)}</span></p>
            <p className="break-all text-xs text-dim">{e.detail}</p>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

function Ask({ project, changed }: { project: string; changed: () => Promise<void> }) {
  const ports = useLoad<Port[]>('/hardware/ports')
  const { busy, error, run } = useAction()
  const [text, setText] = useState('10')
  const seconds = Number(text), fits = Number.isInteger(seconds) && seconds >= 1 && seconds <= 60
  // Loading firmware takes no listening time, so a wrong number here must not stop it.
  const ask = (body: { kind: 'upload' } | { kind: 'monitor'; seconds: number }, port: string) => run(async () => { await call(`/projects/${project}/hardware/approvals`, 'POST', { ...body, port }); await changed() })
  return (
    <Panel title="Boards on this computer" action={<button type="button" className="btn" disabled={busy} onClick={() => run(ports.reload)}>Look again</button>}>
      <div className="space-y-3">
        <p className="text-dim">Looking at the list opens no port. A request starts nothing, and a new one replaces the one before.</p>
        <Problem>{error ?? ports.error}</Problem>
        {!ports.data && !ports.error && <Loading what="Looking for boards" lines={2} />}
        {ports.data?.length === 0 && <Empty>No board found. Plug it in with a USB data cable, then look again.</Empty>}
        <div><Field label="Seconds to listen (1 to 60)"><input type="number" min={1} max={60} value={text} aria-invalid={!fits} aria-describedby="seconds-help" onChange={(e) => setText(e.target.value)} /></Field>
          <p id="seconds-help" role="status" className="mt-1 text-warn">{!fits && 'Type a whole number from 1 to 60 to ask for listening.'}</p></div>
        <ul className="divide-y divide-line">
          {ports.data?.map((p) => (
            <li key={p.port} className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-line/70 bg-ink/20 px-3 py-3">
              <div className="min-w-0"><p className="font-medium">{p.port} {p.chip}</p><p className="break-all text-dim">{p.description} {p.vid_pid} {p.serial}</p>{p.problem && <p className="text-warn">{p.problem}</p>}</div>
              {!p.problem && (
                <div className="flex flex-wrap gap-2">
                  <button type="button" className="btn min-h-9" disabled={busy || !project} onClick={() => ask({ kind: 'upload' }, p.port)}>Request: load firmware</button>
                  <button type="button" className="btn min-h-9" disabled={busy || !project || !fits} onClick={() => ask({ kind: 'monitor', seconds }, p.port)}>Request: listen</button>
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
  const [value, setValue] = useState('')
  const [unit, setUnit] = useState('')
  const [bad, setBad] = useState(false) // the browser gives an empty text for a number it cannot read
  const send = (result: string) => run(async () => {
    if (bad) throw new Error('The measured number cannot be read. Correct it or empty the field. Nothing was saved')
    await save({ item, result, note, ...(value && { value: Number(value), unit }) }); setNote(''); setValue('') })
  return (
    <li className="space-y-2 rounded-md border border-line/70 bg-ink/20 p-3">
      <p className="font-medium">{test.do}</p>
      <p className="text-dim">Expect: {test.expect}</p>
      {last ? <Badge tone={last.result === 'passed' ? 'good' : 'bad'}><span className="whitespace-normal break-words">{last.result === 'passed' ? 'Passed' : 'Failed'}, {last.source}, {when(last.at)}. {typeof last.value === 'number' && `Measured ${last.value} ${last.unit}. `}{last.note}</span></Badge> : <Badge tone="warn" open>Not done</Badge>}
      <div className="grid grid-cols-1 gap-3 sm:max-w-lg sm:grid-cols-2">
        <Field label="Measured number (optional)"><input type="number" step="any" value={value} onChange={(e) => { setValue(e.target.value); setBad(e.target.validity.badInput) }} /></Field>
        <Field label="Unit"><input value={unit} maxLength={12} placeholder="V" onChange={(e) => setUnit(e.target.value)} /></Field>
      </div>
      <Field label="What you saw"><input value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} /></Field>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn min-h-9" disabled={busy} onClick={() => send('passed')}>It passed</button>
        <button type="button" className="btn min-h-9" disabled={busy} onClick={() => send('failed')}>It failed</button>
      </div>
      <Problem>{error}</Problem>
    </li>
  )
}

function Bench({ report, project }: { report: Extract<Artifact, { type: 'TestReport' }>; project: string }) {
  const path = `/artifacts/${report.id}/bench-results`
  const { data, error, reload } = useLoad<BenchResult[]>(path)
  const save = async (body: unknown) => { await call(path, 'POST', body); await reload() }
  return (
    <Panel title={`Bench tests, version ${report.version}`} action={data && <span className="text-dim">{report.content.bench_tests.filter((_, i) => data.some((r) => r.item === i)).length} of {report.content.bench_tests.length} reported</span>}>
      <p className="text-dim">You do these on the real thing. Dagsmith writes down what you report and cannot check it. To count it in the audit and the documents, do those two again <a className="link" href={`#/projects/${project}/plan`}>in the plan</a>.</p>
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
  return <><Problem>{error}</Problem>{report ? <Bench report={report} project={id} /> : data && <Panel title="Bench tests"><Empty>This project has no test report yet.</Empty></Panel>}</>
}

export function SafetyCenter() {
  const projects = useLoad<Project[]>('/projects')
  const { data, error, reload } = useLoad<Approvals>('/hardware/approvals')
  const events = useLoad<LogEvent[]>('/events?safety=true&limit=10')
  const reloadEvents = events.reload
  const work = useWork()
  const [chosen, setChosen] = useState('')
  const [seen, setSeen] = useState<string[]>([]) // requests that were open on this visit
  const project = chosen || (projects.data?.[0]?.id ?? '')

  // A stop in the assistant or another window can change a request, so follow what the shared poll sees.
  const outside = work.hardware.map((h) => `${h.id} ${h.outcome}`).join()
  useOnChange(outside, reload)
  useEffect(() => {
    if (!data) return
    setSeen((old) => { const more = data.approvals.filter((a) => isOpen(a) && !old.includes(a.id)); return more.length ? [...old, ...more.map((a) => a.id)] : old })
    void reloadEvents()
  }, [data, reloadEvents])
  const changed = async () => { await Promise.all([reload(), work.reload()]) }

  const open = data?.approvals.filter(isOpen) ?? []
  // One that just ended stays in place, so its error and the text from the board are not lost.
  const ended = data?.approvals.filter((a) => !isOpen(a) && seen.includes(a.id)) ?? []
  const decisions = work.projects?.flatMap((p) => p.results.filter((r) => r.needs_decision).map((r) => ({ p, r }))) ?? []
  return (
    <Page art="safety" title="Safety center" about="Digital work runs by itself. A physical action needs your approval here, for exact files, one port and one board, for ten minutes, once.">
      <div role="note" className="rounded-md border border-bad/60 bg-bad/10 px-4 py-3">
        <p className="font-semibold">A software stop does not replace a physical switch.</p>
        <p>Keep a hand switch or plug that cuts the power within reach. Dagsmith can hang, and a board keeps running without it. Dagsmith certifies nothing.</p>
      </div>
      <Problem retry={() => { void projects.reload(); void reload() }}>{projects.error ?? error}</Problem>
      <Panel title="Waiting for you now" action={<span className="font-mono text-xs text-dim">{open.length} open</span>} className={open.length ? 'border-warn/60' : ''}>
        <p className="max-w-prose text-sm text-dim">Each approval covers exactly the values shown, works once and ends after 10 minutes. If anything changes, it is void.</p>
        {!data && !error && <div className="mt-3"><Loading what="Loading requests" /></div>}
        {data && !open.length && <p className="mt-3"><Badge tone="good">No physical action waits for you</Badge></p>}
        <ul className="divide-y divide-line">{data && [...open, ...ended].map((a) => <Decide key={a.id} a={a} checklist={data.checklist} changed={changed} />)}</ul>
        {decisions.length > 0 && (
          <div className="mt-3 border-t border-line pt-3">
            <h3 className="font-semibold">Design decisions, made in the project</h3>
            <ul className="mt-1 space-y-1">{decisions.map(({ p, r }) => <li key={r.id}><a className="link" href={`#/projects/${p.id}`}>{p.name}: {typeName(r.type)}, version {r.version}</a></li>)}</ul>
          </div>
        )}
      </Panel>
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <div className="min-w-0 space-y-4">
          <Field label="Project" hint="For a new request and for the bench tests"><select value={project} onChange={(e) => setChosen(e.target.value)}>{projects.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
          <Ask project={project} changed={changed} />
          {project && <ProjectBench key={project} id={project} />}
        </div>
        <div className="min-w-0 space-y-4">
          {data && <History approvals={data.approvals} checklist={data.checklist} />}
          <Problem>{events.error}</Problem>
          <Events data={events.data} />
        </div>
      </div>
    </Page>
  )
}
