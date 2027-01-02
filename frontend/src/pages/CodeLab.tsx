import { useEffect, useId, useState, type ReactNode } from 'react'
import { call, useLoad } from '../api'
import { colored } from '../components/FileViewer'
import { Copyable, Table } from '../components/Table'
import { Badge, Empty, Facts, Field, List, Loading, Page, Panel, Problem, Tabs, useAction, useNotify, when, words, type Tone } from '../ui'
import { useWork } from '../work'

type Limits = { seconds?: number; memory_mb?: number; processes?: number; cpus?: number; network?: string }
type Sandbox = { ready: boolean; detail: string; image: string; command: string | null; limits: Limits }
type Run = {
  id: string; what: 'program' | 'tests'; files: Record<string, string>; image: string; limits: Limits; started_at: string; seconds: number
  status: 'ran' | 'failed' | 'timed_out' | 'out_of_memory' | 'refused'; exit_code: number | null; detail: string; output: string
}
type ProgramLine = { id: string; project_id: string | null; parent_id: string | null; name: string; request: string; author: string; created_at: string; sha256: string }
type Program = ProgramLine & { notes: string[]; files: Record<string, string>; runs: Run[] }
type CodeFile = { name: string; text: string }
/** A new version of `parent`: your own text when there are `files`, else a model writes it. */
type Start = { parent: Program; request: string; files?: CodeFile[] }

const LIMIT = 200
const at = (id: string) => `#/code/${encodeURIComponent(id)}`
const writer = (author: string) => (author === 'you' ? 'You' : author)
const limits = (l: Limits = {}) => [l.seconds && `${l.seconds} s`, l.memory_mb && `${l.memory_mb} MB of memory`, l.processes && `${l.processes} processes`, l.cpus && `${l.cpus} CPU`,
  l.network && (l.network === 'none' ? 'no network' : `network: ${l.network}`)].filter(Boolean).join(', ')

// Never green: a run in the sandbox does not prove that the program is right.
const STATUS: Record<Run['status'], [string, Tone]> = {
  ran: ['Ran to the end', 'accent'], failed: ['Failed', 'bad'], timed_out: ['Stopped: it took too long', 'bad'], out_of_memory: ['Stopped: it used too much memory', 'bad'], refused: ['Refused, nothing was run', 'warn'],
}
const statusText = (r: Run) => (r.status === 'ran' && r.what === 'tests' ? 'Test command finished' : STATUS[r.status]?.[0] ?? words(String(r.status)))

const FIX = '\n\n--- Fix this version ---\n', OUTPUT_LIMIT = 6000
/** The first request, then this version's code and what its run said. An older fix is cut off, so the text does not grow with every round. */
const fixRequest = (p: Program, r: Run) => `${p.request.split(FIX)[0]}${FIX}The ${r.what === 'tests' ? 'tests' : 'program'} ended with: ${statusText(r)}${r.exit_code === null ? '' : `, exit code ${r.exit_code}`}. ${r.detail}

Output${r.output.length > OUTPUT_LIMIT ? ` (only the last ${OUTPUT_LIMIT} characters)` : ''}:
${r.output.slice(-OUTPUT_LIMIT) || '(nothing)'}

Code:
${Object.entries(p.files).map(([name, text]) => `=== ${name} ===\n${text}`).join('\n')}`

/** How long something has been going on. Only the text is read aloud, not every second. */
function Waiting({ children }: { children: string }) {
  const [from] = useState(Date.now), [now, tick] = useState(from)
  useEffect(() => { const t = setInterval(() => tick(Date.now()), 1000); return () => clearInterval(t) }, [])
  const s = Math.round((now - from) / 1000)
  return <div className="flex flex-wrap gap-x-3"><p role="status">{children}</p><span aria-hidden className="font-mono text-xs leading-6 text-dim">{s >= 60 && `${Math.floor(s / 60)} min `}{s % 60} s</span></div>
}

function SandboxLine({ box }: { box: ReturnType<typeof useLoad<Sandbox>> }) {
  const { data, error, reload } = box
  return (
    <section aria-label="Sandbox" className="panel space-y-2 border-accent/40 bg-panel">
      <Problem retry={reload}>{error}</Problem>
      {!data ? !error && <Loading what="Checking the sandbox" lines={1} /> : <>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1"><Badge tone={data.ready ? 'accent' : 'warn'} open={!data.ready}>{data.ready ? 'Sandbox ready' : 'Sandbox not ready'}</Badge><span className="text-dim">Per-run limits: <span className="font-mono text-xs">{limits(data.limits)}</span></span></div>
        {data.detail && <p className="break-words">{data.detail}</p>}
        {!data.ready && <>
          {data.command && <><p>Run this in a terminal on this PC. Dagsmith does not run it for you.</p><div className="code"><Copyable text={data.command} what="command" /></div></>}
          <button type="button" className="btn" onClick={reload}>Check again</button>
        </>}
      </>}
    </section>
  )
}

function ProgramForm({ start, close }: { start?: Start; close?: () => void }) {
  const { projects } = useWork()
  const say = useNotify()
  const { busy, error, submit } = useAction()
  const [name, setName] = useState(start?.parent.name ?? ''), [request, setRequest] = useState(start?.request ?? ''), [project, setProject] = useState(start?.parent.project_id ?? '')
  const [own, setOwn] = useState(!!start?.files), [files, setFiles] = useState<CodeFile[]>(start?.files ?? [{ name: 'main.py', text: '' }])
  const group = useId()
  const change = (i: number, part: Partial<CodeFile>) => setFiles(files.map((f, j) => (j === i ? { ...f, ...part } : f)))
  const save = submit(async () => {
    const twice = own && files.find((f, i) => files.findIndex((x) => x.name === f.name) !== i)
    if (twice) throw new Error(`Two files have the name "${twice.name}". Give one of them another name.`)
    const here = location.hash
    const made = await call<Program>('/code/programs', 'POST', { name, request, project_id: project || undefined, parent_id: start?.parent.id, files: own ? Object.fromEntries(files.map((f) => [f.name, f.text])) : undefined })
    say(`Saved ${made.name}`, 'good')
    if (location.hash === here) location.hash = at(made.id) // you may have gone to another page while the model was writing
  })
  return (
    <Panel title={!start ? 'Describe a program' : own ? 'Change it' : 'Ask for a fix'}>
      <form onSubmit={save} className="space-y-4">
        <fieldset disabled={busy} className="min-w-0 space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Name"><input required maxLength={120} autoFocus={!!start} value={name} onChange={(e) => setName(e.target.value)} /></Field>
            {!start && <Field label="Project (optional)"><select value={project} onChange={(e) => setProject(e.target.value)}><option value="">No project</option>{projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>}
          </div>
          {!start && <fieldset className="flex flex-wrap gap-x-5 gap-y-1"><legend className="mb-1 font-medium">Who writes the code</legend>
            {[false, true].map((mine) => <label key={String(mine)} className="flex items-center gap-2"><input type="radio" name={group} checked={own === mine} onChange={() => setOwn(mine)} />{mine ? 'I paste my own code' : 'A model writes it'}</label>)}</fieldset>}
          <Field label="What it must do"><textarea required rows={start && !own ? 14 : 4} value={request} onChange={(e) => setRequest(e.target.value)} placeholder="Read a list of numbers from data.csv and print the average." /></Field>
          {own && <div className="space-y-4">
            <p className="text-dim">Python files, and .txt, .csv or .json for data. The program starts in main.py. Tests go in files that start with test_.</p>
            {files.map((f, i) => (
              <div key={i} className="space-y-2">
                <div className="flex flex-wrap items-end gap-2"><div className="min-w-0 grow sm:max-w-xs"><Field label={`Name of file ${i + 1}`}><input required className="font-mono" value={f.name} onChange={(e) => change(i, { name: e.target.value })} /></Field></div>
                  {files.length > 1 && <button type="button" className="btn-quiet" aria-label={`Remove file ${i + 1}, ${f.name}`} onClick={() => setFiles(files.filter((_, j) => j !== i))}>Remove</button>}</div>
                <textarea aria-label={`Text of file ${i + 1}, ${f.name}`} rows={14} wrap="off" spellCheck={false} className="font-mono text-xs" value={f.text} onChange={(e) => change(i, { text: e.target.value })} />
              </div>
            ))}
            <button type="button" className="btn" disabled={files.length >= 12} onClick={() => setFiles([...files, { name: files.some((f) => f.name === 'test_main.py') ? '' : 'test_main.py', text: '' }])}>Add a file</button>
          </div>}
          <div className="flex flex-wrap gap-2"><button className="btn-main">{own ? (start ? 'Save as a new version' : 'Save the program') : start ? 'Ask for a new version' : 'Write the program'}</button>
            {close && <button type="button" className="btn-quiet" onClick={close}>Cancel</button>}</div>
        </fieldset>
        {busy && <Waiting>{own ? 'Saving…' : 'The model is writing. This can take some minutes, and it gives no progress until it is done. Keep this page open.'}</Waiting>}
        <Problem>{error && <>{error}<br />Your text is still here.</>}</Problem>
      </form>
    </Panel>
  )
}

function Programs() {
  const { data, error, reload } = useLoad<ProgramLine[]>(`/code/programs?limit=${LIMIT}`)
  const { projects } = useWork()
  return (
    <Panel title="Programs">
      <Problem retry={reload}>{error}</Problem>
      {!data ? !error && <Loading what="Loading the programs" lines={4} /> : !data.length ? <Empty>No program is kept here yet. Describe one above.</Empty> : <>
        <Table caption="" head={['Name', 'Version', 'Written by', 'Project', 'When']} rows={data.map((p) => [<a className="link" href={at(p.id)}>{p.name}</a>, p.parent_id ? 'Changed' : 'First', writer(p.author), projects?.find((x) => x.id === p.project_id)?.name ?? '', when(p.created_at)])} />
        {data.length === LIMIT && <p className="mt-2 text-dim">The newest {LIMIT} programs are shown.</p>}
      </>}
    </Panel>
  )
}

function RunCard({ run, fix }: { run: Run; fix?: () => void }) {
  return (
    <li className="card space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line pb-2">
        <p className="flex min-w-0 flex-wrap gap-x-4"><Badge tone={STATUS[run.status]?.[1] ?? 'dim'} open={run.status !== 'ran'}><span className="whitespace-normal">{statusText(run)}</span></Badge>
          <span>{run.what === 'tests' ? 'Tests' : 'Program'}</span><span className="text-dim">{run.exit_code === null ? 'No exit code' : `Exit code ${run.exit_code}`}, {+run.seconds.toFixed(2)} s, {when(run.started_at)}</span></p>
        {fix && <button type="button" className="btn" onClick={fix}>Ask for a fix</button>}
      </div>
      {run.detail && <p className="break-words">{run.detail}</p>}
      {run.output ? <pre className="code max-h-96 whitespace-pre-wrap break-words" tabIndex={0} role="group" aria-label="Output">{run.output}</pre> : run.status !== 'refused' && <p className="text-dim">It printed nothing.</p>}
      <details><summary className="font-semibold">Limits, image and file hashes</summary>
        <Facts rows={[['Limits', limits(run.limits) || 'Not recorded'], ['Image', <span className="break-all font-mono text-xs">{run.image || 'Not recorded'}</span>], ...Object.entries(run.files).map(([name, hash]): [string, ReactNode] => [name, <Copyable text={hash} what={`SHA-256 of ${name}`} />])]} />
      </details>
    </li>
  )
}

function One({ id, box }: { id: string; box: ReturnType<typeof useLoad<Sandbox>> }) {
  const { data: p, error, reload } = useLoad<Program>(`/code/programs/${encodeURIComponent(id)}`)
  const { projects } = useWork()
  const [file, setFile] = useState('main.py'), [form, setForm] = useState<Start>(), [running, setRunning] = useState<Run['what']>()
  const action = useAction()
  const why = useId()
  const back = <a className="btn-quiet" href="#/code">Back to all programs</a>
  if (!p) return <div className="space-y-4">{back}{error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the program" lines={6} />}</div>
  const go = (what: Run['what']) => { setRunning(what); return action.run(async () => { await call(`/code/programs/${encodeURIComponent(id)}/runs`, 'POST', { what, sha256: p.sha256 }); await Promise.all([reload(), box.reload()]) }) }
  const names = Object.keys(p.files).sort((a, b) => +(b === 'main.py') - +(a === 'main.py') || a.localeCompare(b)), tests = names.some((n) => /^test_.*\.py$/.test(n))
  const closed = !box.data ? 'The state of the sandbox is not known, so nothing can run.' : !box.data.ready ? 'The sandbox is not ready, so nothing can run. See above what is missing.' : ''
  const project = projects?.find((x) => x.id === p.project_id)
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">{back}<h2 className="min-w-0 break-words">{p.name}</h2></div>
      <Problem retry={reload}>{error}</Problem>
      {form && <ProgramForm start={form} close={() => setForm(undefined)} />}
      <Panel title="Program" action={!form && <button type="button" className="btn" onClick={() => setForm({ parent: p, request: p.request, files: names.map((name) => ({ name, text: p.files[name] })) })}>Change it</button>}>
        <div className="space-y-4">
        <Facts rows={[['Written by', writer(p.author)], ['When', when(p.created_at)], ...(project ? [['Project', project.name] as [string, string]] : []), ...(p.parent_id ? [['Made from', <a className="link" href={at(p.parent_id)}>The version before</a>] as [string, ReactNode]] : []), ['SHA-256', <Copyable text={p.sha256} what="hash of this version" />]]} />
          <details open={p.request.length < 600}><summary className="font-semibold">What it must do</summary><p className="mt-1 whitespace-pre-wrap break-words">{p.request}</p></details>
          <List title="Notes" items={p.notes} />
          <div className="overflow-hidden rounded-md border border-line bg-ink/30 p-2">
            <Tabs label="Program files" value={file} onChange={setFile} tabs={names.map((n) => ({ id: n, label: n, content: <pre className="code max-h-[70vh]" tabIndex={0} role="group" aria-label={`Text of ${n}`}>{p.files[n] ? colored(p.files[n], n) : <span className="text-dim">This file is empty.</span>}</pre> }))} />
          </div>
        </div>
      </Panel>
      <Panel title="Run in sandbox" action={<span className="text-xs text-dim">Locked container · no network</span>}>
        <div className="space-y-3">
          <p className="max-w-prose">Read the files first. This version runs only in the locked container on this PC, without network. Tests that the same model wrote are weak proof: when they pass, the program can still be wrong.</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-main disabled:opacity-50" disabled={action.busy || !!closed} aria-describedby={why} onClick={() => go('program')}>Run program</button>
            <button type="button" className="btn disabled:opacity-50" disabled={action.busy || !!closed || !tests} aria-describedby={why} onClick={() => go('tests')}>Run tests</button>
          </div>
          <p id={why} className="text-warn empty:hidden">{closed || (!tests && 'This version has no test file, so there are no tests to run.')}</p>
          {action.busy && <Waiting>{`Running the ${running}…${box.data?.limits.seconds ? ` It is stopped after ${box.data.limits.seconds} s.` : ''}`}</Waiting>}
          <Problem>{action.error}</Problem>
        </div>
      </Panel>
      <Panel title={`Results · ${p.runs.length}`}>
        {p.runs.length ? <ul aria-label="Results, newest first" className="space-y-3">{p.runs.map((r) => <RunCard key={r.id} run={r} fix={!form && r.status !== 'ran' && r.status !== 'refused' ? () => setForm({ parent: p, request: fixRequest(p, r) }) : undefined} />)}</ul> : <Empty>This version was never run.</Empty>}
        {p.runs.length === 20 && <p className="mt-2 text-dim">Only the newest 20 results are shown.</p>}
      </Panel>
    </div>
  )
}

/** `#/code/<program id>`, or every program without an id. */
export function CodeLab({ id }: { id?: string }) {
  const box = useLoad<Sandbox>('/code/sandbox')
  return (
    <Page art="workspace" title="Code lab" about="Let a model write a small Python program, or paste your own. Read it, then run it in a locked container.">
      <SandboxLine box={box} />
      {id ? <One key={id} id={id} box={box} /> : <><ProgramForm /><Programs /></>}
    </Page>
  )
}
