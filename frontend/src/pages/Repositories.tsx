import { useRef, useState, type ReactNode } from 'react'
import { call, downloadFile, useLoad, type Project } from '../api'
import { Copyable, Table } from '../components/Table'
import { Badge, Confirm, Empty, Facts, Field, Loading, Panel, Problem, useAction, when, words, type Tone } from '../ui'
import type { Requirement } from './Sdlc'

type RepositoryLine = { id: string; name: string; path: string; created_by: string; created_at: string; has_history: boolean }
type Repository = RepositoryLine & {
  problem: string; branch: string | null; head: string | null; changed: { state: string; path: string }[]; changed_total: number
  branches: { name: string; commit: string }[]; commits: { commit: string; author: string; at: string; subject: string }[]
  files_total: number; languages: { language: string; files: number }[]; tests: string[]; tests_total: number; capped: boolean
}
export type TestState = 'not_executed' | 'passed' | 'failed' | 'skipped' | 'blocked' | 'inconclusive'
export type ChangeLine = {
  id: string; repository_id: string; title: string; author: string; requirements: { id: string; key: string; version: number }[]
  files: { path: string; action: 'write' | 'delete'; sha256: string | null }[]; base_sha: string; commit_sha: string; branch: string
  status: 'proposed' | 'approved' | 'rejected' | 'applied' | 'withdrawn'; created_at: string; decided_by: string | null; decided_at: string | null
  decision_reason: string; accepted_untested: boolean; applied_at: string | null; withdrawn_at: string | null; test_state: TestState; test_run_id: string | null
}
export type Change = ChangeLine & { diff: string; hidden: number }
export type TestRunLine = {
  id: string; project_id: string; repository_id: string; change_id: string | null; commit_sha: string; tree_sha256: string; image: string; started_at: string; seconds: number
  exit_code: number | null; timed_out: boolean; state: TestState; detail: string; counts: Record<string, number>
}
export type TestRun = TestRunLine & { command: string[]; output: string; tests: { name: string; state: string; seconds: number; detail: string }[] }
type TraceLink = { id: string; from_id: string; to_type: string; to_id: string; link_type: string; test_name: string | null; retired_at: string | null }
type Inspection = { id: string; requirement_id: string; requirement_version: number; commit_sha: string; inspector: string; passed: boolean; note: string; created_at: string }
type Release = {
  id: string; commit_sha: string; version: string; channel: string; notes: string; files: Record<string, string>; created_by: string; created_at: string
  folder: string; intact: boolean; problem: string
}

const TEST_TONE: Record<TestState, Tone> = { passed: 'good', failed: 'bad', blocked: 'warn', inconclusive: 'warn', skipped: 'dim', not_executed: 'dim' }
const CHANGE_TONE: Record<ChangeLine['status'], Tone> = { proposed: 'warn', approved: 'accent', applied: 'good', rejected: 'bad', withdrawn: 'dim' }
const short = (commit: string) => commit.slice(0, 10)
const FILE_LIMIT = 150_000
const textBytes = (text: string) => new TextEncoder().encode(text).length
const TestBadge = ({ state }: { state: TestState }) => <Badge tone={TEST_TONE[state]} open={state !== 'passed' && state !== 'failed'}>Tests: {words(state)}</Badge>

function Diff({ text }: { text: string }) {
  if (!text) return <p className="text-dim">No difference.</p>
  return (
    <pre tabIndex={0} aria-label="Diff" className="max-h-[60vh] overflow-auto rounded border border-line bg-ink p-3 font-mono text-xs leading-5">
      {text.split('\n').map((line, i) => (
        <div key={i} className={/^(\+\+\+|---|diff |index )/.test(line) ? 'text-dim' : line[0] === '+' ? 'text-good' : line[0] === '-' ? 'text-bad' : line[0] === '@' ? 'text-accent' : ''}>{line || ' '}</div>
      ))}
    </pre>
  )
}

function RepositoryDetails({ id, tested }: { id: string; tested: () => void }) {
  const repo = useLoad<Repository>(`/repositories/${id}`)
  const [diff, setDiff] = useState<{ diff: string; capped: boolean }>()
  const action = useAction()
  const [ran, setRan] = useState<TestRunLine>()
  const test = action.submit(async (f) => {
    setRan(await call<TestRunLine>(`/repositories/${id}/test-runs`, 'POST', { revision: f.revision }))
    tested()
  })
  const r = repo.data
  if (!r) return repo.error ? <Problem retry={repo.reload}>{repo.error}</Problem> : <Loading what="Reading the repository" />
  if (r.problem) return <Problem retry={repo.reload}>{r.problem}</Problem>
  return (
    <div className="mt-3 space-y-3 rounded border border-line/70 p-3 text-sm">
      <Facts rows={[
        ['Folder', <Copyable key="p" text={r.path} what="folder" />], ['Branch', r.branch ?? 'No branch is checked out'], ['Commit', <Copyable key="h" text={r.head!} what="commit" />],
        ['Files', `${r.files_total}, ${r.tests_total} of them tests`], ['Languages', r.languages.map((l) => `${l.language} ${l.files}`).join(', ') || 'None'],
        ['Not committed yet', r.changed_total ? `${r.changed_total} files` : 'Nothing'],
      ]} />
      {r.capped && <p className="text-warn">This repository is large, so some lists are cut.</p>}
      {r.changed_total > 0 && (
        <div className="space-y-2">
          <button type="button" className="btn" disabled={action.busy} onClick={() => void action.run(async () => setDiff(await call(`/repositories/${id}/diff`)))}>Show what is not committed</button>
          {diff && <><Diff text={diff.diff} />{diff.capped && <p className="text-warn">The diff is longer than this. The rest is not shown.</p>}<p className="text-dim">New files that Git does not follow are not in it.</p></>}
        </div>
      )}
      <details>
        <summary className="cursor-pointer font-medium">Newest commits</summary>
        <ul className="mt-2 space-y-1">{r.commits.map((c) => <li key={c.commit} className="break-words"><code className="text-xs">{short(c.commit)}</code> {c.subject} <span className="text-dim">{c.author}, {when(c.at)}</span></li>)}</ul>
      </details>
      <form onSubmit={test} className="flex flex-wrap items-end gap-2">
        <Field label="Run the tests of a branch or commit"><input name="revision" required maxLength={200} defaultValue="HEAD" /></Field>
        <button type="submit" className="btn" disabled={action.busy}>{action.busy ? 'Working…' : 'Run in the sandbox'}</button>
      </form>
      {ran && <div role="status" className="space-y-1"><TestBadge state={ran.state} /><p className="break-words">{ran.detail}</p></div>}
      <Problem>{action.error}</Problem>
    </div>
  )
}

type ProposedFile = { id: number; path: string; text: string; remove: boolean }
function ProposeForm({ repositories, requirements, reload }: { repositories: RepositoryLine[]; requirements: Requirement[]; reload: () => Promise<void> }) {
  const action = useAction()
  const nextFile = useRef(1)
  const [files, setFiles] = useState<ProposedFile[]>([{ id: 0, path: '', text: '', remove: false }])
  const [linked, setLinked] = useState<string[]>([])
  const [fileError, setFileError] = useState('')
  const [pending, setPending] = useState<Record<number, number>>({})
  const reads = useRef<Record<number, number>>({})
  const waiting = Object.keys(pending).length > 0
  const edit = (i: number, more: Partial<ProposedFile>) => setFiles((prev) => prev.map((f, j) => (j === i ? { ...f, ...more } : f)))
  const settle = (id: number) => setPending((prev) => {
    if (!(id in prev)) return prev
    const next = { ...prev }
    delete next[id]
    return next
  })
  const readFile = (row: ProposedFile, file: File) => {
    const ticket = (reads.current[row.id] ?? 0) + 1
    reads.current[row.id] = ticket
    setPending((prev) => ({ ...prev, [row.id]: file.size }))
    void file.text().then((text) => {
      if (reads.current[row.id] !== ticket) return
      setFiles((prev) => prev.map((x) => (x.id === row.id ? { ...x, path: x.path || file.name, text } : x)))
      settle(row.id)
    }).catch(() => {
      if (reads.current[row.id] === ticket) {
        setFileError(`Could not read ${file.name} as text.`)
        settle(row.id)
      }
    })
  }
  const drop = (id: number) => {
    delete reads.current[id]
    settle(id)
    setFiles((prev) => prev.filter((x) => x.id !== id))
  }
  const usedBytes = (skip: number) => files.reduce((n, x) => n + (x.id === skip || x.remove ? 0 : (pending[x.id] ?? textBytes(x.text))), 0)
  const propose = action.submit(async (f) => {
    if (waiting) {
      setFileError('Wait for the chosen file to finish loading.')
      return
    }
    await call(`/repositories/${f.repository}/changes`, 'POST', {
      title: f.title, base: f.base, requirement_ids: linked, files: files.map((x) => ({ path: x.path, text: x.remove ? null : x.text })),
    })
    reads.current = {}
    setPending({})
    setFiles([{ id: nextFile.current++, path: '', text: '', remove: false }])
    await reload()
  })
  return (
    <form onSubmit={propose} className="mt-3 space-y-3">
      <div className="grid gap-3 md:grid-cols-3">
        <Field label="Repository"><select name="repository">{repositories.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select></Field>
        <Field label="Title"><input name="title" required maxLength={200} /></Field>
        <Field label="Start from"><input name="base" required maxLength={200} defaultValue="HEAD" /></Field>
      </div>
      {requirements.length > 0 && (
        <fieldset><legend className="mb-1 font-medium">For these requirements</legend>
          {requirements.map((r) => (
            <label key={r.id} className="mr-4 inline-flex items-center gap-2 text-sm">
              <input type="checkbox" checked={linked.includes(r.id)} onChange={(e) => setLinked(e.target.checked ? [...linked, r.id] : linked.filter((x) => x !== r.id))} />{r.key} {r.title}
            </label>
          ))}
        </fieldset>
      )}
      {files.map((f, i) => (
        <div key={f.id} className="space-y-2 rounded border border-line/70 p-3">
          <Field label={`File ${i + 1}`} hint="A path inside the repository, such as src/main.py"><input required maxLength={400} value={f.path} onChange={(e) => edit(i, { path: e.target.value })} /></Field>
          {!f.remove && <Field label={`Choose a text file ${i + 1}`} hint="Loads the whole file into the proposal. All files together may hold at most 150 KB.">
            <input type="file" disabled={waiting} accept=".py,.js,.jsx,.mjs,.ts,.tsx,.html,.css,.c,.h,.cpp,.hpp,.ino,.java,.kt,.go,.rs,.rb,.php,.swift,.sql,.sh,.ps1,.bat,.cmd,.md,.json,.yml,.yaml,.toml,.xml,.txt" onChange={(e) => {
              const file = e.target.files?.[0]
              if (!file) return
              e.target.value = ''
              if (waiting) return
              if (file.size > FILE_LIMIT || usedBytes(f.id) + file.size > FILE_LIMIT) {
                reads.current[f.id] = (reads.current[f.id] ?? 0) + 1
                settle(f.id)
                setFileError(file.size > FILE_LIMIT ? `${file.name} is larger than 150 KB. Choose a smaller text file.` : `${file.name} would make the files larger than 150 KB together. Choose a smaller text file.`)
                return
              }
              setFileError('')
              readFile(f, file)
            }} />
          </Field>}
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.remove} onChange={(e) => edit(i, { remove: e.target.checked })} />Delete this file</label>
          {!f.remove && <Field label={`Whole new text of file ${i + 1}`}><textarea rows={6} className="font-mono text-xs" spellCheck={false} value={f.text} onChange={(e) => edit(i, { text: e.target.value })} /></Field>}
          {files.length > 1 && <button type="button" className="btn" onClick={() => drop(f.id)}>Leave out file {i + 1}</button>}
        </div>
      ))}
      <button type="button" className="btn" onClick={() => setFiles((prev) => [...prev, { id: nextFile.current++, path: '', text: '', remove: false }])}>Add another file</button>
      <Problem>{fileError}</Problem>
      <Problem>{action.error}</Problem>
      <button type="submit" className="btn-main" disabled={action.busy || waiting}>{action.busy ? 'Working…' : 'Propose change'}</button>
      <p className="text-xs text-dim">This makes a commit in Dagsmith's own copy. Your folder stays as it is until you apply an approved change.</p>
    </form>
  )
}

/** The person signs the commit that is on the screen, so the decision always sends that one. */
function ChangeDetails({ id, reload }: { id: string; reload: () => Promise<void> }) {
  const load = useLoad<Change>(`/changes/${id}`)
  const action = useAction()
  const [read, setRead] = useState(false), [untested, setUntested] = useState(false), [reason, setReason] = useState('')
  const [ask, setAsk] = useState<'apply' | 'revert'>()
  const c = load.data
  if (!c) return load.error ? <Problem retry={load.reload}>{load.error}</Problem> : <Loading what="Loading the change" />
  const post = (step: string, body?: object) => action.run(async () => {
    try {
      await call(`/changes/${id}/${step}`, 'POST', body)
    } finally {
      await Promise.all([load.reload(), reload()]) // a refusal often means that the page is old
    }
  })
  const passed = c.test_state === 'passed'
  const same = { commit: c.commit_sha }
  return (
    <div className="mt-3 space-y-3 rounded border border-line/70 p-3 text-sm">
      <Facts rows={[
        ['Exact commit', <Copyable key="c" text={c.commit_sha} what="commit" />], ['Starts from', <Copyable key="b" text={c.base_sha} what="base commit" />], ['Branch', c.branch],
        ['Files', c.files.map((f) => `${f.path}${f.action === 'delete' ? ' (deleted)' : ''}`).join(', ')],
        ...(c.decided_at ? [['Decision', `${c.accepted_untested ? 'Approved without passed tests' : c.status === 'rejected' ? 'Rejected' : 'Approved'} by ${c.decided_by}, ${when(c.decided_at)}. ${c.decision_reason}`] as [string, string]] : []),
      ]} />
      {c.hidden > 0 && <p className="text-warn">{c.hidden} places in this diff are hidden because they look like a key. Look at them with Git before you approve.</p>}
      <Diff text={c.diff} />
      {(c.status === 'proposed' || c.status === 'approved' || c.status === 'applied') && (
        <button type="button" className="btn" disabled={action.busy} onClick={() => post('test-runs')}>{action.busy ? 'Working…' : 'Run its tests in the sandbox'}</button>
      )}
      {c.status === 'proposed' && (
        <form className="space-y-2 rounded border border-line/70 p-3" onSubmit={(e) => { e.preventDefault(); void post('decision', { ...same, approve: true, accept_untested: !passed && untested, reason }) }}>
          <label className="flex items-start gap-2"><input type="checkbox" className="mt-1" checked={read} onChange={(e) => setRead(e.target.checked)} /><span className="min-w-0 break-all">I read the diff of commit {c.commit_sha}</span></label>
          {!passed && <label className="flex items-center gap-2"><input type="checkbox" checked={untested} onChange={(e) => setUntested(e.target.checked)} />Approve although its tests have not passed</label>}
          <Field label={!passed && untested ? 'Why is it fine without passed tests?' : 'Reason or note'}><input value={reason} required={!passed && untested} maxLength={8000} onChange={(e) => setReason(e.target.value)} /></Field>
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="btn-main" disabled={action.busy || !read || (!passed && !untested)}>Approve this commit</button>
            <button type="button" className="btn" disabled={action.busy} onClick={() => post('decision', { ...same, approve: false, reason })}>Reject</button>
          </div>
        </form>
      )}
      <div className="flex flex-wrap gap-2">
        {c.status === 'approved' && <button type="button" className="btn-main" disabled={action.busy} onClick={() => setAsk('apply')}>Apply to my repository</button>}
        {(c.status === 'proposed' || c.status === 'approved') && <button type="button" className="btn" disabled={action.busy} onClick={() => post('withdraw', same)}>Withdraw</button>}
        {c.status === 'applied' && <button type="button" className="btn" disabled={action.busy} onClick={() => setAsk('revert')}>Take the branch back</button>}
      </div>
      <Problem>{action.error}</Problem>
      {ask && (
        <Confirm title={ask === 'apply' ? 'Apply this change?' : 'Take the branch back?'} yes={ask === 'apply' ? 'Make the branch' : 'Delete the branch'} danger={ask === 'revert'}
          onNo={() => setAsk(undefined)} onYes={() => { setAsk(undefined); void post(ask, same) }}>
          {ask === 'apply' ? <p>Your repository gets one new branch, {c.branch}, at commit {short(c.commit_sha)}. Nothing is checked out, merged or pushed.</p>
            : <p>The branch {c.branch} is deleted from your repository. What you merged from it stays.</p>}
        </Confirm>
      )}
    </div>
  )
}

const useRequirements = (project: Project) => useLoad<Requirement[]>(`/projects/${project.id}/requirements?include_history=true`)
const alive = (all?: Requirement[]) => (all ?? []).filter((r) => r.status !== 'retired')

export function CodeChanges({ project }: { project: Project }) {
  const repos = useLoad<RepositoryLine[]>(`/projects/${project.id}/repositories`)
  const changes = useLoad<ChangeLine[]>(`/projects/${project.id}/changes`)
  const runs = useLoad<TestRunLine[]>(`/projects/${project.id}/test-runs`)
  const reqs = useRequirements(project)
  const action = useAction()
  const removeAction = useAction()
  const [repo, setRepo] = useState<string>(), [open, setOpen] = useState<string>()
  const add = action.submit(async (f) => {
    await call(`/projects/${project.id}/repositories`, 'POST', { path: f.path })
    await repos.reload()
  })
  return (
    <div className="space-y-5">
      <Panel title="Repositories">
        <Problem retry={repos.reload}>{repos.error}</Problem>
        {!repos.data && !repos.error && <Loading what="Loading repositories" />}
        {repos.data?.length === 0 && <Empty>No repository yet. Add the folder of a Git repository on this computer.</Empty>}
        <ul className="divide-y divide-line">
          {repos.data?.map((r) => (
            <li key={r.id} className="py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="min-w-0 break-words font-medium">{r.name} <span className="text-xs text-dim">{r.path}</span></p>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className="btn" aria-expanded={repo === r.id} onClick={() => setRepo(repo === r.id ? undefined : r.id)}>{repo === r.id ? 'Close' : `Look at ${r.name}`}</button>
                  {!r.has_history && (
                    <button type="button" className="btn" disabled={removeAction.busy} onClick={() => void removeAction.run(() => call(`/repositories/${r.id}`, 'DELETE').then(async () => { await Promise.all([repos.reload(), changes.reload(), runs.reload()]) }))}>
                      {removeAction.busy ? 'Removing…' : 'Remove link'}
                    </button>
                  )}
                  {r.has_history && (
                    <span className="self-center text-xs text-dim">Removal locked: change or test history exists.</span>
                  )}
                </div>
              </div>
              {repo === r.id && <RepositoryDetails id={r.id} tested={() => void changes.reload()} />}
            </li>
          ))}
        </ul>
        <form onSubmit={add} className="mt-3 flex flex-wrap items-end gap-2">
          <Field label="Folder of a repository" hint="Dagsmith only reads it, until you apply an approved change"><input name="path" required maxLength={1000} placeholder="C:\projects\my-app" /></Field>
          <button type="submit" className="btn" disabled={action.busy}>Add repository</button>
        </form>
        <Problem>{action.error}</Problem>
        <Problem>{removeAction.error}</Problem>
      </Panel>
      <Panel title="Changes">
        <Problem retry={changes.reload}>{changes.error}</Problem>
        {!changes.data && !changes.error && <Loading what="Loading changes" />}
        {changes.data?.length === 0 && <Empty>No change has been proposed yet.</Empty>}
        <ul className="divide-y divide-line">
          {changes.data?.map((c) => (
            <li key={c.id} className="py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="min-w-0 break-words font-medium">{c.title} <code className="text-xs text-dim">{short(c.commit_sha)}</code></p>
                <span className="flex flex-wrap items-center gap-3"><TestBadge state={c.test_state} /><Badge tone={CHANGE_TONE[c.status]} open={c.status === 'proposed'}>{words(c.status)}</Badge></span>
              </div>
              <p className="text-xs text-dim">By {c.author}, {when(c.created_at)}. {c.requirements.length ? `For ${c.requirements.map((r) => r.key).join(', ')}.` : 'Not linked to a requirement.'}</p>
              <button type="button" className="btn mt-2" aria-expanded={open === c.id} onClick={() => setOpen(open === c.id ? undefined : c.id)}>{open === c.id ? 'Close' : 'Read and decide'}</button>
              {open === c.id && <ChangeDetails id={c.id} reload={changes.reload} />}
            </li>
          ))}
        </ul>
        {!!repos.data?.length && (
          <details className="mt-4">
            <summary className="cursor-pointer font-medium">Propose a change</summary>
            <ProposeForm repositories={repos.data} requirements={alive(reqs.data)} reload={changes.reload} />
          </details>
        )}
      </Panel>
    </div>
  )
}

function RunDetails({ id, project }: { id: string; project: Project }) {
  const load = useLoad<TestRun>(`/test-runs/${id}`)
  const reqs = useRequirements(project)
  const links = useLoad<TraceLink[]>(`/projects/${project.id}/trace-links?active_only=true`)
  const action = useAction()
  const downloadAction = useAction()
  const [retiring, setRetiring] = useState<string>()
  const retireAction = useAction()
  const link = action.submit(async (f) => {
    await call(`/projects/${project.id}/trace-links`, 'POST', { from_type: 'test_run', from_id: id, to_type: 'requirement', to_id: f.requirement, link_type: 'verifies', test_name: f.test })
    await links.reload()
  })
  const retire = retireAction.submit(async (f) => {
    await call(`/trace-links/${f.link}/retire`, 'POST', { reason: f.reason })
    setRetiring(undefined)
    await links.reload()
  })
  const r = load.data
  if (!r) return load.error ? <Problem retry={load.reload}>{load.error}</Problem> : <Loading what="Loading the test run" />
  const proven = (links.data ?? []).filter((l) => l.from_id === id && l.link_type === 'verifies')
  const name = (l: TraceLink) => reqs.data?.find((q) => q.id === l.to_id)?.key ?? words(l.to_type)
  const good = r.tests.filter((t) => t.state === 'passed')
  return (
    <div className="mt-3 space-y-3 rounded border border-line/70 p-3 text-sm">
      <Facts rows={[
        ['Exact commit', <Copyable key="c" text={r.commit_sha} what="commit" />], ['Digest of the files', r.tree_sha256 ? <Copyable key="t" text={r.tree_sha256} what="digest" /> : 'None'],
        ['Exit code', r.exit_code ?? 'None'], ['Time', `${r.seconds} s${r.timed_out ? ', stopped at the limit' : ''}`], ['Image', r.image || 'Nothing was started'],
      ]} />
      {r.tests.length > 0 && <Table caption="Tests" head={['Test', 'Result', 'Seconds']} rows={r.tests.map((t) => [
        <span key="n" className="break-all">{t.name}{t.detail && <span className="block whitespace-pre-wrap font-mono text-xs font-normal text-dim">{t.detail}</span>}</span>,
        <Badge key="s" tone={t.state === 'passed' ? 'good' : t.state === 'failed' || t.state === 'error' ? 'bad' : 'dim'}>{words(t.state)}</Badge>, t.seconds])} />}
      {r.command.length > 0 && <details><summary className="cursor-pointer font-medium">Exact command</summary><pre className="mt-2 overflow-auto whitespace-pre-wrap break-all font-mono text-xs">{r.command.join(' ')}</pre></details>}
      {r.output && <details><summary className="cursor-pointer font-medium">Output</summary><pre tabIndex={0} className="mt-2 max-h-80 overflow-auto font-mono text-xs">{r.output}</pre></details>}
      <button type="button" className="btn" disabled={downloadAction.busy} onClick={() => void downloadAction.run(() => downloadFile(`/test-runs/${id}/junit.xml`, `test-run-${id}.xml`))}>
        {downloadAction.busy ? 'Preparing…' : 'Download JUnit XML'}
      </button>
      <Problem>{downloadAction.error}</Problem>
      {proven.length > 0 && <ul aria-label="Links to requirements" className="space-y-2">{proven.map((l) => (
        <li key={l.id} className="break-words">
          <span>{l.test_name} checks {name(l)}.</span>
          {retiring === l.id ? (
            <form onSubmit={retire} className="mt-2 flex flex-wrap items-end gap-2">
              <input type="hidden" name="link" value={l.id} />
              <Field label="Reason for retiring this link"><input name="reason" required maxLength={8000} /></Field>
              <button type="submit" className="btn" disabled={retireAction.busy}>Confirm retirement</button>
              <button type="button" className="btn" onClick={() => setRetiring(undefined)}>Cancel</button>
            </form>
          ) : <button type="button" className="btn ml-2" onClick={() => setRetiring(l.id)}>Retire link</button>}
        </li>
      ))}</ul>}
      <Problem>{retireAction.error}</Problem>
      {good.length > 0 && alive(reqs.data).length > 0 && (
        <form onSubmit={link} className="flex flex-wrap items-end gap-2">
          <Field label="This test"><select name="test">{good.map((t) => <option key={t.name}>{t.name}</option>)}</select></Field>
          <Field label="checks this requirement"><select name="requirement">{alive(reqs.data).map((q) => <option key={q.id} value={q.id}>{q.key} {q.title}</option>)}</select></Field>
          <button type="submit" className="btn" disabled={action.busy}>Link them</button>
        </form>
      )}
      <Problem retry={links.reload}>{links.error}</Problem>
      <Problem>{action.error}</Problem>
    </div>
  )
}

export function TestRuns({ project }: { project: Project }) {
  const runs = useLoad<TestRunLine[]>(`/projects/${project.id}/test-runs`)
  const [open, setOpen] = useState<string>()
  return (
    <Panel title="Test runs">
      <Problem retry={runs.reload}>{runs.error}</Problem>
      {!runs.data && !runs.error && <Loading what="Loading test runs" />}
      {runs.data?.length === 0 && <Empty>No test run yet. Start one from a change or a repository.</Empty>}
      <ul className="divide-y divide-line">
        {runs.data?.map((r) => (
          <li key={r.id} className="py-3">
            <div className="flex flex-wrap items-center justify-between gap-2"><p className="font-medium">Commit <code className="text-xs">{short(r.commit_sha)}</code></p><TestBadge state={r.state} /></div>
            <p className="break-words text-sm">{r.detail}</p>
            <p className="text-xs text-dim">{when(r.started_at)}, {r.counts.total ?? 0} tests, {r.change_id ? 'from a change' : 'from the repository'}.</p>
            <button type="button" className="btn mt-2" aria-expanded={open === r.id} onClick={() => setOpen(open === r.id ? undefined : r.id)}>{open === r.id ? 'Close' : 'Show the run'}</button>
            {open === r.id && <RunDetails id={r.id} project={project} />}
          </li>
        ))}
      </ul>
    </Panel>
  )
}

export function Releases({ project }: { project: Project }) {
  const inspections = useLoad<Inspection[]>(`/projects/${project.id}/inspections`)
  const releases = useLoad<Release[]>(`/projects/${project.id}/releases`)
  const changes = useLoad<ChangeLine[]>(`/projects/${project.id}/changes`)
  const reqs = useRequirements(project)
  const checking = useAction(), making = useAction()
  const [channel, setChannel] = useState('dev')
  const [version, setVersion] = useState('')
  const prereleaseStable = channel === 'stable' && version.split('+', 1)[0].includes('-')
  const usable = (changes.data ?? []).filter((c) => c.status === 'proposed' || c.status === 'approved' || c.status === 'applied')
  const applied = usable.filter((c) => c.status === 'applied')
  const inspect = checking.submit(async (f) => {
    await call(`/projects/${project.id}/inspections`, 'POST', { requirement_id: f.requirement, commit: f.commit, inspector: f.inspector, passed: f.result === 'passed', note: f.note })
    await inspections.reload()
  })
  const release = making.submit(async (f) => {
    await call(`/projects/${project.id}/releases`, 'POST', { change_id: f.change, version: f.version, channel: f.channel, notes: f.notes, confirm_stable: f.confirm_stable === 'on' })
    await releases.reload()
  })
  return (
    <div className="space-y-5">
      <Problem retry={changes.reload}>{changes.error}</Problem>
      <Panel title="Inspections by a person">
        <Problem retry={inspections.reload}>{inspections.error}</Problem>
        {!inspections.data && !inspections.error && <Loading what="Loading inspections" />}
        {inspections.data?.length === 0 && <Empty>No inspection has been recorded yet.</Empty>}
        <ul className="divide-y divide-line">
          {inspections.data?.map((i) => (
            <li key={i.id} className="py-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-medium">{reqs.data?.find((q) => q.id === i.requirement_id)?.key ?? 'Requirement'} version {i.requirement_version} <code className="text-xs text-dim">{short(i.commit_sha)}</code></p>
                <Badge tone={i.passed ? 'good' : 'bad'}>{i.passed ? 'Passed' : 'Failed'}</Badge>
              </div>
              <p className="break-words">{i.note}</p><p className="text-xs text-dim">{i.inspector}, {when(i.created_at)}</p>
            </li>
          ))}
        </ul>
        {usable.length > 0 && alive(reqs.data).length > 0 && (
          <details className="mt-4">
            <summary className="cursor-pointer font-medium">Record an inspection</summary>
            <form onSubmit={inspect} className="mt-3 space-y-3">
              <div className="grid gap-3 md:grid-cols-2">
                <Field label="Requirement"><select name="requirement">{alive(reqs.data).map((q) => <option key={q.id} value={q.id}>{q.key} {q.title}</option>)}</select></Field>
                <Field label="Commit"><select name="commit">{usable.map((c) => <option key={c.id} value={c.commit_sha}>{short(c.commit_sha)} {c.title}</option>)}</select></Field>
                <Field label="Who looked at it"><input name="inspector" required maxLength={80} /></Field>
                <Field label="Result"><select name="result" required defaultValue=""><option value="" disabled>Choose</option><option value="passed">Passed</option><option value="failed">Failed</option></select></Field>
              </div>
              <Field label="What was checked and seen"><textarea name="note" rows={2} required maxLength={8000} /></Field>
              <Problem>{checking.error}</Problem>
              <button type="submit" className="btn-main" disabled={checking.busy}>Save inspection</button>
            </form>
          </details>
        )}
      </Panel>
      <Panel title="Releases">
        <Problem retry={releases.reload}>{releases.error}</Problem>
        {!releases.data && !releases.error && <Loading what="Loading releases" />}
        {releases.data?.length === 0 && <Empty>No release yet. A release needs an applied change and a passed QA gate.</Empty>}
        <ul className="divide-y divide-line">
          {releases.data?.map((r) => (
            <li key={r.id} className="space-y-2 py-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2"><p className="font-medium">{r.version} <span className="text-dim">{r.channel}</span></p>
                <Badge tone={r.intact ? 'good' : 'bad'}>{r.intact ? 'Files unchanged' : 'Files changed'}</Badge></div>
              {r.problem && <p className="text-bad">{r.problem}.</p>}
              <Facts rows={[['Exact commit', <Copyable key="c" text={r.commit_sha} what="commit" />], ['Folder', <Copyable key="f" text={r.folder} what="folder" />],
                ...Object.entries(r.files).map(([n, sha]) => [n, <Copyable key={n} text={sha} what={`SHA-256 of ${n}`} />] as [string, ReactNode])]} />
              {r.notes && <p className="whitespace-pre-wrap break-words">{r.notes}</p>}<p className="text-xs text-dim">By {r.created_by}, {when(r.created_at)}</p>
            </li>
          ))}
        </ul>
        {applied.length > 0 && (
          <details className="mt-4">
            <summary className="cursor-pointer font-medium">Make a release</summary>
            <form onSubmit={release} className="mt-3 space-y-3">
              <div className="grid gap-3 md:grid-cols-3">
                <Field label="Applied change"><select name="change">{applied.map((c) => <option key={c.id} value={c.id}>{short(c.commit_sha)} {c.title}</option>)}</select></Field>
                <Field label="Version" hint="Such as 1.0.0"><input name="version" value={version} onChange={(e) => setVersion(e.target.value)} required maxLength={80} /></Field>
                <Field label="Channel"><select name="channel" value={channel} onChange={(e) => setChannel(e.target.value)}>{['dev', 'alpha', 'beta', 'rc', 'stable'].map((c) => <option key={c}>{c}</option>)}</select></Field>
              </div>
              <Field label="Release notes"><textarea name="notes" rows={3} maxLength={8000} /></Field>
              {channel === 'stable' && <label className="flex items-center gap-2 text-sm"><input type="checkbox" name="confirm_stable" required />I confirm that this is a stable release</label>}
              {prereleaseStable && <p className="text-sm text-bad">Stable releases cannot use prerelease versions such as 1.0.0-rc.1. Choose the rc channel or a final version.</p>}
              <Problem>{making.error}</Problem>
              <button type="submit" className="btn-main" disabled={making.busy || prereleaseStable}>{making.busy ? 'Working…' : 'Make release'}</button>
              <p className="text-xs text-dim">A release is a package of source code on this computer. Nothing is uploaded or deployed.</p>
            </form>
          </details>
        )}
      </Panel>
    </div>
  )
}
