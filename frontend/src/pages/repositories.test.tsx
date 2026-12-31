import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { TOKEN, type Project } from '../api'
import { CodeChanges, Releases, TestRuns, type Change, type TestRun, type TestState } from './Repositories'

const project = { id: 'p1', name: 'App' } as Project
const sha = 'a'.repeat(40), at = '2026-01-01T00:00:00Z'
const change: Change = {
  id: 'c1', repository_id: 'r1', title: 'Add numbers', author: 'local user', requirements: [{ id: 'q1', key: 'REQ-001', version: 1 }],
  files: [{ path: 'calc.py', action: 'write', sha256: 'x' }], base_sha: 'b'.repeat(40), commit_sha: sha, branch: 'dagsmith/c1', status: 'proposed', created_at: at,
  decided_by: null, decided_at: null, decision_reason: '', accepted_untested: false, applied_at: null, withdrawn_at: null, test_state: 'not_executed', test_run_id: null,
  diff: '-    return 0\n+    return a + b', hidden: 0,
}
const run: TestRun = {
  id: 't1', project_id: 'p1', repository_id: 'r1', change_id: 'c1', commit_sha: sha, tree_sha256: 'd'.repeat(64), image: 'sha256:1', started_at: at, seconds: 1, exit_code: 0, timed_out: false,
  state: 'passed', detail: 'All 1 tests passed', counts: { passed: 1, total: 1 }, command: ['docker', 'create'], output: '', tests: [{ name: 'test_calc.T.test_add', state: 'passed', seconds: 0.1, detail: '' }],
}
let answers: Record<string, unknown>
let sent: { url: string; body: unknown }[]
const show = (over: Partial<Change>) => { answers['/api/projects/p1/changes'] = [{ ...change, ...over }]; answers['/api/changes/c1'] = { ...change, ...over } }

beforeEach(() => {
  localStorage.clear()
  localStorage.setItem(TOKEN, 'test-token')
  sent = []
  answers = {
    '/api/projects/p1/repositories': [{ id: 'r1', name: 'my-app', path: 'C:\\my-app', created_by: 'local user', created_at: at, has_history: true }],
    '/api/projects/p1/requirements?include_history=true': [{ id: 'q1', key: 'REQ-001', title: 'Adds', status: 'approved' }],
    '/api/projects/p1/test-runs': [run], '/api/test-runs/t1': run, '/api/projects/p1/trace-links?active_only=true': [], '/api/projects/p1/inspections': [], '/api/projects/p1/releases': [],
  }
  show({})
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method && init.method !== 'GET') { sent.push({ url, body: init.body && JSON.parse(init.body as string) }); return Response.json({}) }
    if (url === '/api/test-runs/t1/junit.xml') return new Response('<testsuite tests="1" />', { status: 200, headers: { 'Content-Type': 'application/xml' } })
    return url in answers ? Response.json(answers[url]) : Response.json({ detail: `Not found ${url}` }, { status: 404 })
  }))
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const open = async () => { render(<CodeChanges project={project} />); fireEvent.click(await screen.findByRole('button', { name: 'Read and decide' })); await screen.findByLabelText('Diff') }

test('an approval names the exact commit on the screen, and needs a reason without passed tests', async () => {
  await open()
  const approve = screen.getByRole<HTMLButtonElement>('button', { name: 'Approve this commit' })
  expect(approve.disabled).toBe(true)
  fireEvent.click(screen.getByLabelText(`I read the diff of commit ${sha}`))
  expect(approve.disabled).toBe(true) // not tested
  fireEvent.click(screen.getByLabelText('Approve although its tests have not passed'))
  const why = screen.getByLabelText<HTMLInputElement>('Why is it fine without passed tests?')
  expect(why.required).toBe(true)
  fireEvent.change(why, { target: { value: 'Only a text' } })
  fireEvent.click(approve)
  await vi.waitFor(() => expect(sent).toEqual([{ url: '/api/changes/c1/decision', body: { commit: sha, approve: true, accept_untested: true, reason: 'Only a text' } }]))
})

test('a tested change is approved without the untested box, and hidden places are said', async () => {
  show({ test_state: 'passed', hidden: 2 })
  await open()
  expect(screen.getByText(/2 places in this diff are hidden/)).toBeTruthy()
  expect(screen.queryByLabelText(/although its tests/)).toBeNull()
  fireEvent.click(screen.getByLabelText(/I read the diff/))
  fireEvent.click(screen.getByRole('button', { name: 'Approve this commit' }))
  await vi.waitFor(() => expect(sent[0].body).toEqual({ commit: sha, approve: true, accept_untested: false, reason: '' }))
})

test('applying asks first and sends the commit', async () => {
  show({ status: 'approved' })
  await open()
  fireEvent.click(screen.getByRole('button', { name: 'Apply to my repository' }))
  expect(sent).toEqual([])
  fireEvent.click(screen.getByText('Make the branch'))
  await vi.waitFor(() => expect(sent).toEqual([{ url: '/api/changes/c1/apply', body: { commit: sha } }]))
})

test('a proposal sends whole files, deletions and requirements', async () => {
  render(<CodeChanges project={project} />)
  fireEvent.click(await screen.findByText('Propose a change'))
  fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Tidy' } })
  fireEvent.click(await screen.findByLabelText('REQ-001 Adds'))
  fireEvent.change(screen.getByLabelText(/^File 1/), { target: { value: 'a.py' } })
  fireEvent.change(screen.getByLabelText('Whole new text of file 1'), { target: { value: 'x = 1\n' } })
  fireEvent.click(screen.getByRole('button', { name: 'Add another file' }))
  fireEvent.change(screen.getByLabelText(/^File 2/), { target: { value: 'old.py' } })
  fireEvent.click(screen.getAllByLabelText('Delete this file')[1])
  fireEvent.click(screen.getByRole('button', { name: 'Propose change' }))
  await vi.waitFor(() => expect(sent).toEqual([{ url: '/api/repositories/r1/changes', body: {
    title: 'Tidy', base: 'HEAD', requirement_ids: ['q1'], files: [{ path: 'a.py', text: 'x = 1\n' }, { path: 'old.py', text: null }] } }]))
})

test('loading a file does not overwrite changes made while it was being read', async () => {
  render(<CodeChanges project={project} />)
  fireEvent.click(await screen.findByText('Propose a change'))
  let resolveText!: (text: string) => void
  const file = new File(['ignored'], 'loaded.py', { type: 'text/plain' })
  Object.defineProperty(file, 'text', { value: () => new Promise<string>((resolve) => { resolveText = resolve }) })
  fireEvent.change(screen.getByLabelText(/^Choose a text file 1/), { target: { files: [file] } })
  fireEvent.change(screen.getByLabelText(/^File 1/), { target: { value: 'typed.py' } })
  resolveText('from file\n')
  await vi.waitFor(() => expect((screen.getByLabelText('Whole new text of file 1') as HTMLTextAreaElement).value).toBe('from file\n'))
  expect((screen.getByLabelText(/^File 1/) as HTMLInputElement).value).toBe('typed.py')
})

test('picked files are limited to 150 KB together, not only one at a time', async () => {
  render(<CodeChanges project={project} />)
  fireEvent.click(await screen.findByText('Propose a change'))
  const pick = (name: string, text: string) => {
    const file = new File([text], name, { type: 'text/plain' })
    Object.defineProperty(file, 'text', { value: () => Promise.resolve(text) })
    return file
  }
  const first = 'x'.repeat(100_000)
  fireEvent.change(screen.getByLabelText(/^Choose a text file 1/), { target: { files: [pick('a.py', first)] } })
  await vi.waitFor(() => expect((screen.getByLabelText('Whole new text of file 1') as HTMLTextAreaElement).value).toBe(first))
  fireEvent.click(screen.getByRole('button', { name: 'Add another file' }))
  fireEvent.change(screen.getByLabelText(/^Choose a text file 2/), { target: { files: [pick('b.py', 'y'.repeat(50_001))] } })
  expect(screen.getByRole('alert').textContent).toContain('b.py would make the files larger than 150 KB together')
  expect((screen.getByLabelText('Whole new text of file 2') as HTMLTextAreaElement).value).toBe('')
  expect(sent).toEqual([])
})

test('a proposal waits for a picked file to finish loading', async () => {
  render(<CodeChanges project={project} />)
  fireEvent.click(await screen.findByText('Propose a change'))
  let resolveText!: (text: string) => void
  const file = new File(['x = 1\n'], 'loaded.py', { type: 'text/plain' })
  Object.defineProperty(file, 'text', { value: () => new Promise<string>((resolve) => { resolveText = resolve }) })
  const picker = screen.getByLabelText(/^Choose a text file 1/) as HTMLInputElement
  fireEvent.change(picker, { target: { files: [file] } })
  const submit = screen.getByRole('button', { name: 'Propose change' }) as HTMLButtonElement
  expect(submit.disabled).toBe(true)
  expect(picker.disabled).toBe(true)
  resolveText('x = 1\n')
  await vi.waitFor(() => expect(submit.disabled).toBe(false))
  expect(picker.disabled).toBe(false)
  expect((screen.getByLabelText('Whole new text of file 1') as HTMLTextAreaElement).value).toBe('x = 1\n')
})

test('a file read does not land in another row after the first row is left out', async () => {
  render(<CodeChanges project={project} />)
  fireEvent.click(await screen.findByText('Propose a change'))
  let resolveText!: (text: string) => void
  const file = new File(['ignored'], 'loaded.py', { type: 'text/plain' })
  Object.defineProperty(file, 'text', { value: () => new Promise<string>((resolve) => { resolveText = resolve }) })
  fireEvent.change(screen.getByLabelText(/^Choose a text file 1/), { target: { files: [file] } })
  fireEvent.click(screen.getByRole('button', { name: 'Add another file' }))
  fireEvent.click(screen.getByRole('button', { name: 'Leave out file 1' }))
  await act(async () => { resolveText('old\n'); await Promise.resolve() })
  expect((screen.getByLabelText(/^File 1/) as HTMLInputElement).value).toBe('')
  expect((screen.getByLabelText('Whole new text of file 1') as HTMLTextAreaElement).value).toBe('')
})

test('every test state has its own words, and only a pass is shown as good', async () => {
  const states: TestState[] = ['not_executed', 'passed', 'failed', 'skipped', 'blocked', 'inconclusive']
  answers['/api/projects/p1/test-runs'] = states.map((state) => ({ ...run, id: state, state }))
  const { container } = render(<TestRuns project={project} />)
  for (const text of ['not executed', 'passed', 'failed', 'skipped', 'blocked', 'inconclusive']) expect(await screen.findByText(`Tests: ${text}`)).toBeTruthy()
  expect(container.querySelectorAll('.text-good')).toHaveLength(1)
})

test('a passed test is linked to a requirement', async () => {
  render(<TestRuns project={project} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Show the run' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Link them' }))
  await vi.waitFor(() => expect(sent).toEqual([{ url: '/api/projects/p1/trace-links', body: {
    from_type: 'test_run', from_id: 't1', to_type: 'requirement', to_id: 'q1', link_type: 'verifies', test_name: 'test_calc.T.test_add' } }]))
})

test('a stable release needs its box, and a changed package is shown', async () => {
  show({ status: 'applied', test_state: 'passed' })
  answers['/api/projects/p1/releases'] = [{ id: 'l1', commit_sha: sha, version: '0.9.0', channel: 'beta', notes: '', files: { 'a.zip': 'f'.repeat(64) }, created_by: 'local user', created_at: at, folder: 'C:\\x', intact: false, problem: 'a.zip was changed after the release' }]
  render(<Releases project={project} />)
  expect(await screen.findByText('Files changed')).toBeTruthy()
  fireEvent.click(await screen.findByText('Make a release'))
  const form = screen.getByRole('button', { name: 'Make release' }).closest('form')!
  expect(within(form).queryByLabelText(/I confirm/)).toBeNull()
  fireEvent.change(within(form).getByLabelText(/^Version/), { target: { value: '1.0.0' } })
  fireEvent.change(within(form).getByLabelText('Channel'), { target: { value: 'stable' } })
  fireEvent.click(within(form).getByLabelText(/I confirm/))
  fireEvent.click(within(form).getByRole('button', { name: 'Make release' }))
  await vi.waitFor(() => expect(sent[0]).toEqual({ url: '/api/projects/p1/releases', body: { change_id: 'c1', version: '1.0.0', channel: 'stable', notes: '', confirm_stable: true } }))
})

test('the stable release form blocks prerelease versions but allows a final version', async () => {
  show({ status: 'applied', test_state: 'passed' })
  render(<Releases project={project} />)
  fireEvent.click(await screen.findByText('Make a release'))
  const version = screen.getByLabelText(/^Version/) as HTMLInputElement
  const channel = screen.getByLabelText('Channel') as HTMLSelectElement
  const submit = screen.getByRole('button', { name: 'Make release' }) as HTMLButtonElement

  fireEvent.change(version, { target: { value: '1.0.0-rc.1' } })
  fireEvent.change(channel, { target: { value: 'stable' } })
  expect(submit.disabled).toBe(true)
  expect(screen.getByText(/Stable releases cannot use prerelease versions/)).toBeTruthy()
  expect(sent).toEqual([])

  fireEvent.change(version, { target: { value: '1.0.0' } })
  expect(submit.disabled).toBe(false)
})


test('an inspection has no result until the person picks one', async () => {
  render(<Releases project={project} />)
  fireEvent.click(await screen.findByText('Record an inspection'))
  expect(screen.getByLabelText<HTMLSelectElement>('Result').value).toBe('')
  fireEvent.change(screen.getByLabelText('Who looked at it'), { target: { value: 'Sam' } })
  fireEvent.change(screen.getByLabelText('Result'), { target: { value: 'failed' } })
  fireEvent.change(screen.getByLabelText('What was checked and seen'), { target: { value: 'Wrong sum' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save inspection' }))
  await vi.waitFor(() => expect(sent[0].body).toEqual({ requirement_id: 'q1', commit: sha, inspector: 'Sam', passed: false, note: 'Wrong sum' }))
})


test('a test run can download its generated JUnit report with the API token in the header', async () => {
  let resolveCreated!: () => void
  const created = new Promise<void>((resolve) => { resolveCreated = resolve })
  const create = vi.fn(() => {
    resolveCreated()
    return 'blob:test-report'
  })
  const revoke = vi.fn()
  vi.stubGlobal('URL', { createObjectURL: create, revokeObjectURL: revoke })
  render(<TestRuns project={project} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Show the run' }))
  const timers = vi.spyOn(window, 'setTimeout')
  fireEvent.click(await screen.findByRole('button', { name: 'Download JUnit XML' }))
  // This promise resumes only after createObjectURL and the download's synchronous
  // continuation have completed, including registration of the cleanup timer.
  await created
  expect(fetch).toHaveBeenCalledWith('/api/test-runs/t1/junit.xml', {
    headers: { Authorization: 'Bearer test-token' },
  })
  expect(timers).toHaveBeenCalledWith(expect.any(Function), 1000)
  expect(revoke).not.toHaveBeenCalled()
  // Invoke the download's deferred cleanup, not a waitFor helper's own timer.
  const cleanup = timers.mock.calls.find(([callback, delay]) => delay === 1000 && callback.toString().includes('revokeObjectURL'))?.[0]
  expect(typeof cleanup).toBe('function')
  if (typeof cleanup === 'function') cleanup()
  expect(revoke).toHaveBeenCalledWith('blob:test-report')
  timers.mockRestore()
})


test('a test link can be retired only after a reason is supplied', async () => {
  answers['/api/projects/p1/trace-links?active_only=true'] = [{
    id: 'link1', from_id: 't1', to_type: 'requirement', to_id: 'q1', link_type: 'verifies',
    test_name: 'test_calc.T.test_add', retired_at: null,
  }]
  render(<TestRuns project={project} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Show the run' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Retire link' }))
  const reason = screen.getByLabelText('Reason for retiring this link')
  expect((reason as HTMLInputElement).required).toBe(true)
  fireEvent.change(reason, { target: { value: 'The test no longer covers this requirement.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Confirm retirement' }))
  await vi.waitFor(() => expect(sent).toContainEqual({
    url: '/api/trace-links/link1/retire', body: { reason: 'The test no longer covers this requirement.' },
  }))
})


test('an unused repository can be unlinked without removing its folder', async () => {
  answers['/api/projects/p1/changes'] = []
  answers['/api/projects/p1/test-runs'] = []
  answers['/api/projects/p1/repositories'] = [{ ...(answers['/api/projects/p1/repositories'] as Record<string, unknown>[])[0], has_history: false }]
  render(<CodeChanges project={project} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Remove link' }))
  await vi.waitFor(() => expect(sent).toContainEqual({ url: '/api/repositories/r1', body: undefined }))
})


test('a repository with history outside the newest test-run list still cannot be unlinked', async () => {
  answers['/api/projects/p1/changes'] = []
  answers['/api/projects/p1/test-runs'] = []
  render(<CodeChanges project={project} />)
  await screen.findByRole('button', { name: 'Look at my-app' })
  expect(screen.queryByRole('button', { name: 'Remove link' })).toBeNull()
  expect(screen.getByText('Removal locked: change or test history exists.')).toBeTruthy()
})
