import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { CodeLab } from './CodeLab'

const at = '2026-12-29T10:00:00Z', limits = { seconds: 30, memory_mb: 256, processes: 32, cpus: 1, network: 'none' }
const ready = { ready: true, detail: '', image: 'python:3', command: null, limits }
const run = { id: 'r1', program_id: 'p1', what: 'program', files: { 'main.py': 'f00d' }, image: 'python@sha256:1', limits, started_at: at, seconds: 0.5, status: 'ran', exit_code: 0, detail: '', output: 'hello' }
const program = { id: 'p1', project_id: null, parent_id: null, name: 'Average', request: 'Print the average.', author: 'qwen-coder', created_at: at, sha256: 'abc123', notes: ['Reads <b>no</b> file.'],
  files: { 'main.py': 'print("hello")\n', 'test_main.py': 'import unittest\n' }, runs: [] as object[] }

let answers: Record<string, unknown>
const no = (status: number, detail: string) => Response.json({ detail }, { status })
const sent = (path: string) => vi.mocked(fetch).mock.calls.filter(([u, i]) => u === `/api/code${path}` && i?.method === 'POST').map(([, i]) => JSON.parse(i!.body as string))
beforeEach(() => {
  location.hash = '#/code'
  answers = { 'GET /sandbox': ready, 'GET /programs?limit=200': [program], 'GET /programs/p1': program, 'POST /programs': { ...program, id: 'p2' }, 'POST /programs/p1/runs': run }
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => { const a = await answers[`${init.method} ${url.replace('/api/code', '')}`]; return a instanceof Response ? a : a ? Response.json(a) : no(404, 'Not found') }))
})
afterEach(cleanup)
const button = (name: string) => screen.findByRole('button', { name }) as Promise<HTMLButtonElement>
const type = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })

test('it says what it loads, then the state of the sandbox and the programs', async () => {
  render(<CodeLab />)
  expect(screen.getByText('Checking the sandbox…')).toBeTruthy()
  expect(screen.getByText('Loading the programs…')).toBeTruthy()
  expect(await screen.findByText('Sandbox ready')).toBeTruthy()
  expect(screen.getByText(/30 s, 256 MB of memory, 32 processes, 1 CPU, no network/)).toBeTruthy()
  expect((await screen.findByRole('link', { name: 'Average' })).getAttribute('href')).toBe('#/code/p1')
})

test('not ready: the command stands there to copy, and nothing can run', async () => {
  answers['GET /sandbox'] = { ...ready, ready: false, detail: 'The image is missing.', command: 'docker pull python:3' }
  render(<CodeLab id="p1" />)
  expect(await screen.findByText('docker pull python:3')).toBeTruthy()
  await button('Copy the command')
  expect((await button('Run program')).disabled && (await button('Run tests')).disabled).toBe(true)
  expect(screen.getByText(/The sandbox is not ready, so nothing can run/)).toBeTruthy()
  answers['GET /sandbox'] = ready
  fireEvent.click(await button('Check again'))
  await waitFor(async () => expect((await button('Run program')).disabled).toBe(false))
})

test('a model writes a program: the wait is shown, an error keeps the text, and the new one opens', async () => {
  let answer!: (r: Response) => void
  answers['POST /programs'] = new Promise((done) => { answer = done })
  render(<CodeLab />)
  type('Name', 'Sorter'); type('What it must do', 'Sort a list.')
  fireEvent.click(await button('Write the program'))
  expect(await screen.findByText(/can take some minutes/)).toBeTruthy()
  answer(no(502, 'The provider did not answer.'))
  expect((await screen.findByRole('alert')).textContent).toContain('The provider did not answer.')
  expect((screen.getByLabelText('What it must do') as HTMLTextAreaElement).value).toBe('Sort a list.')
  answers['POST /programs'] = { ...program, id: 'p2' }
  fireEvent.click(await button('Write the program'))
  await waitFor(() => expect(location.hash).toBe('#/code/p2'))
  expect(sent('/programs')).toEqual([{ name: 'Sorter', request: 'Sort a list.' }, { name: 'Sorter', request: 'Sort a list.' }])
})

test('a finished program does not pull you back from another page', async () => {
  let answer!: (p: unknown) => void
  answers['POST /programs'] = new Promise((done) => { answer = done })
  render(<CodeLab />)
  type('Name', 'Sorter'); type('What it must do', 'Sort a list.')
  fireEvent.click(await button('Write the program'))
  await screen.findByText(/can take some minutes/)
  location.hash = '#/projects'
  answer({ ...program, id: 'p2' })
  await waitFor(() => expect(screen.queryByText(/can take some minutes/)).toBeNull())
  expect(location.hash).toBe('#/projects')
})

test('your own code is sent as files, and two files with one name are not lost', async () => {
  render(<CodeLab />)
  fireEvent.click(screen.getByLabelText('I paste my own code'))
  type('Name', 'Mine'); type('What it must do', 'Print 1.'); type('Text of file 1, main.py', 'print(1)')
  fireEvent.click(await button('Add a file'))
  type('Name of file 2', 'main.py')
  fireEvent.click(await button('Save the program'))
  expect((await screen.findByRole('alert')).textContent).toContain('Two files have the name "main.py"')
  expect(sent('/programs')).toEqual([])
  type('Name of file 2', 'test_main.py')
  fireEvent.click(await button('Save the program'))
  await waitFor(() => expect(sent('/programs')).toEqual([{ name: 'Mine', request: 'Print 1.', files: { 'main.py': 'print(1)', 'test_main.py': '' } }]))
})

test('the files can be read, and both buttons send the hash of the version on the screen', async () => {
  render(<CodeLab id="p1" />)
  expect((await screen.findByLabelText('Text of main.py')).textContent).toBe('print("hello")\n')
  fireEvent.keyDown(screen.getByRole('tab', { name: 'main.py' }), { key: 'ArrowRight' })
  expect(screen.getByLabelText('Text of test_main.py').textContent).toBe('import unittest\n')
  expect(screen.getByText('qwen-coder')).toBeTruthy()
  expect(screen.getByText('Reads <b>no</b> file.')).toBeTruthy()
  expect(screen.getByText(/only in the locked container on this PC, without network.*weak proof/)).toBeTruthy()
  await waitFor(async () => expect((await button('Run program')).disabled).toBe(false))
  answers['GET /programs/p1'] = { ...program, runs: [run] }
  fireEvent.click(await button('Run program'))
  expect(await screen.findByText('Ran to the end')).toBeTruthy()
  await waitFor(async () => expect((await button('Run tests')).disabled).toBe(false))
  fireEvent.click(await button('Run tests'))
  await waitFor(() => expect(sent('/programs/p1/runs')).toEqual([{ what: 'program', sha256: 'abc123' }, { what: 'tests', sha256: 'abc123' }]))
})

test('a run that the server does not take says why', async () => {
  answers['POST /programs/p1/runs'] = no(409, 'Another run is going on.')
  render(<CodeLab id="p1" />)
  await waitFor(async () => expect((await button('Run program')).disabled).toBe(false))
  fireEvent.click(await button('Run program'))
  expect((await screen.findByRole('alert')).textContent).toContain('Another run is going on.')
})

test('every status in plain words, and output is text, never HTML', async () => {
  const html = '<img src=x onerror=alert(1)><b>bold</b>'
  answers['GET /programs/p1'] = { ...program, runs: [
    { ...run, id: 'a', status: 'refused', exit_code: null, seconds: 0, limits: {}, detail: 'The image is missing.', output: '' }, { ...run, id: 'b', status: 'timed_out', exit_code: null, output: '' },
    { ...run, id: 'c', status: 'out_of_memory', exit_code: 137 }, { ...run, id: 'd', status: 'failed', exit_code: 1, output: html }, { ...run, id: 'e', what: 'tests' }] }
  const { container } = render(<CodeLab id="p1" />)
  const cards = within(await screen.findByRole('list', { name: 'Results, newest first' })).getAllByRole('listitem')
  const said = ['Refused, nothing was run', 'Stopped: it took too long', 'Stopped: it used too much memory', 'Failed', 'Test run ended, exit code 0']
  said.forEach((text, i) => expect(cards[i].textContent).toContain(text))
  expect(cards.map((c) => !!within(c).queryByRole('button', { name: 'Ask for a fix' }))).toEqual([false, true, true, true, false])
  expect(within(cards[3]).getByLabelText('Output').textContent).toBe(html)
  expect(container.querySelector('img, pre b')).toBeNull()
  expect(within(cards[3]).getByText('f00d')).toBeTruthy()
  expect(within(cards[2]).getByText(/Exit code 137, 0.5 s/)).toBeTruthy()
})

test('a change is saved as a new version', async () => {
  render(<CodeLab id="p1" />)
  fireEvent.click(await button('Change it'))
  type('Text of file 1, main.py', 'print("bye")\n')
  fireEvent.click(await button('Save as a new version'))
  await waitFor(() => expect(location.hash).toBe('#/code/p2'))
  expect(sent('/programs')).toEqual([{ name: 'Average', request: 'Print the average.', parent_id: 'p1', files: { 'main.py': 'print("bye")\n', 'test_main.py': 'import unittest\n' } }])
})

test('a fix is only prepared: you press the button, and an older fix is not sent again', async () => {
  answers['GET /programs/p1'] = { ...program, request: 'Print the average.\n\n--- Fix this version ---\nold trouble', runs: [{ ...run, status: 'failed', exit_code: 1, output: 'ZeroDivisionError' }] }
  render(<CodeLab id="p1" />)
  fireEvent.click(await button('Ask for a fix'))
  const text = (screen.getByLabelText('What it must do') as HTMLTextAreaElement).value
  for (const part of ['Print the average.', 'ZeroDivisionError', 'exit code 1', '=== main.py ===\nprint("hello")']) expect(text).toContain(part)
  expect(text).not.toContain('old trouble')
  expect(sent('/programs')).toEqual([])
  fireEvent.click(await button('Ask for a new version'))
  await waitFor(() => expect(sent('/programs')).toEqual([{ name: 'Average', request: text, parent_id: 'p1' }]))
})
