import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import { colored, FileViewer } from '../components/FileViewer'

const at = '2026-01-01T00:00:00Z'
const project = { id: 'p1', name: 'Waterer', description: 'Water my plant', status: 'AWAITING_APPROVAL', disciplines: ['Electronics'], folder: 'C:/x', created_at: at, updated_at: at }
const task = (key: string, agent: string, status: string, note = '') => ({ id: key, key, agent, title: `Task of ${agent}`, description: '', acceptance: '', status, attempts: 1, note, needs: [], started_at: null, finished_at: null })
const tasks = [task('plan', 'planner', 'succeeded'), task('T1', 'electronics_engineer', 'succeeded'), task('T2', 'embedded_engineer', 'blocked', 'Waiting for your approval: Circuit'), task('T3', 'odd', 'succeeded')]
const base = { version: 1, model: 'm', state: 'proposed', created_at: at, needs_decision: false, decision: null }
const circuit = { ...base, id: 'c1', task_id: 'T1', type: 'CircuitDesign', author: 'electronics_engineer', needs_decision: true, content: { components: [], wiring: [], checks: [], warnings: [], not_covered: [] } }
const odd = { ...base, id: 'o1', task_id: 'T3', type: 'FutureThing', author: 'odd', content: { hello: '<b>x</b>' } }
const code = '// <img src=x>\r\nint main() { return 0x1F; }\r\n'
let answers: Record<string, unknown>
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => init?.method === 'POST' ? Response.json(null) : Response.json(answers[url] ?? null))
const posts = () => fetchMock.mock.calls.filter(([, i]) => i?.method === 'POST').map(([u]) => u)

beforeEach(() => {
  answers = {
    '/api/work': [], '/api/hardware/approvals': { checklist: {}, approvals: [] }, '/api/agents': [], '/api/settings': { operator_name: '' }, '/api/models': [], '/api/providers': [],
    '/api/projects/p1': project, '/api/projects/p1/tasks': tasks, '/api/projects/p1/artifacts': [circuit, odd], '/api/events?project_id=p1&limit=200': [],
    '/api/projects/p1/files': [{ path: 'firmware/src/main.cpp', bytes: 2048 }], '/api/projects/p1/file?path=firmware%2Fsrc%2Fmain.cpp': { path: 'firmware/src/main.cpp', text: code },
  }
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockClear()
})
afterEach(cleanup)

test('another tab still points to the decision, and says why a result is missing', async () => {
  location.hash = '#/projects/p1/build'
  render(<App />)
  expect(await screen.findByText('Circuit design waits for your decision')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Read it and decide' }).getAttribute('href')).toBe('#/projects/p1/overview')
  expect(screen.queryByRole('button', { name: 'Approve this circuit' })).toBeNull()
  expect(screen.getByText('Waiting for your approval: Circuit')).toBeTruthy()
  expect(screen.getByText('Not in this plan: Software package.')).toBeTruthy()
})

test('a kind of result this page does not know is shown as plain text', async () => {
  location.hash = '#/projects/p1/documents'
  render(<App />)
  expect(await screen.findByText(/"hello": "<b>x<\/b>"/)).toBeTruthy()
})

test('planning again asks first and names the waiting decision', async () => {
  location.hash = '#/projects/p1/nonsense'
  render(<App />)
  await screen.findByText('Your decision is needed')
  const plan = screen.getByRole('button', { name: 'Plan this project' })
  fireEvent.click(plan)
  const box = screen.getByRole('dialog', { hidden: true })
  expect(within(box).getByText(/Circuit design version 1 waits for your decision. It is dropped/)).toBeTruthy()
  fireEvent.click(within(box).getByText('Cancel'))
  expect(posts()).toEqual([])
  fireEvent.click(plan)
  fireEvent.click(screen.getByText('Replace the plan'))
  await waitFor(() => expect(posts()).toEqual(['/api/projects/p1/plan']))
})

test('a new result in the shared work loads its content, and typed details survive a look at another tab', async () => {
  answers['/api/projects/p1/artifacts'] = []
  answers['/api/work'] = [{ id: 'p1', name: 'Waterer', status: project.status, updated_at: at, tasks, results: [] }]
  location.hash = '#/projects/p1'
  render(<App />)
  fireEvent.change(await screen.findByLabelText('Description'), { target: { value: 'Two plants' } })
  answers['/api/projects/p1/artifacts'] = [circuit]
  answers['/api/work'] = [{ id: 'p1', name: 'Waterer', status: project.status, updated_at: at, tasks, results: [circuit] }]
  document.dispatchEvent(new Event('visibilitychange'))
  expect(await screen.findByText('Your decision is needed')).toBeTruthy()
  fireEvent.click(screen.getByRole('tab', { name: 'History' }))
  await screen.findByText('All versions of results')
  fireEvent.click(screen.getByRole('tab', { name: 'Overview' }))
  expect((await screen.findByLabelText('Description') as HTMLTextAreaElement).value).toBe('Two plants')
})

test('a finished task can be asked for again, only with a reason', async () => {
  location.hash = '#/projects/p1/plan'
  render(<App />)
  fireEvent.click((await screen.findAllByRole('button', { name: 'Do it again' }))[0])
  const go = () => screen.getAllByRole('button', { name: 'Do it again' }).find((b) => b.className.includes('btn-main')) as HTMLButtonElement
  expect(go().disabled).toBe(true)
  fireEvent.change(screen.getByLabelText(/What should be different/), { target: { value: ' Use a stronger pump ' } })
  fireEvent.click(go())
  await waitFor(() => expect(fetchMock.mock.calls.find(([url]) => url === '/api/tasks/T1/redo')?.[1]?.body).toBe('{"reason":"Use a stronger pump"}'))
})

test('a file is shown as text with line numbers', async () => {
  const { container } = render(<FileViewer projectId="p1" />)
  fireEvent.click(await screen.findByRole('button', { name: /main.cpp/ }))
  await screen.findByText('return')
  const [numbers, text] = container.querySelectorAll('pre')
  expect(numbers.textContent).toBe('1\n2')
  expect(text.textContent).toBe(code.replaceAll('\r\n', '\n'))
  expect(container.querySelector('img')).toBeNull()
})

test('coloring never changes the text', () => {
  const samples: [string, string][] = [
    ['a.cpp', '#include <x.h>\n/* open "comment'], ['a.py', 'def f():\n  """doc # no\n  """\n  return "a\\"b" # yes'], ['a.json', '{"a": [1, -2.5e3, true, "b: c"]}'], ['a.ini', '; note\n[env:esp32]\nboard = esp32dev\nplain'], ['a.md', '# x'],
  ]
  for (const [path, text] of samples) {
    const { container } = render(<pre>{colored(text, path)}</pre>)
    expect(container.textContent).toBe(text)
    expect(container.querySelectorAll('span').length > 0).toBe(path !== 'a.md')
  }
  const big = '{"a": 1}'.repeat(125_000)
  expect(colored(big, 'a.json')).toEqual([big])
})
