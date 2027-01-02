import { act, cleanup, fireEvent, render, renderHook, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { call, takeToken, useLoad } from './api'
import { App } from './App'
import { MODELS_CHANGED } from './components/StatusBar'

const project = { id: 'p1', name: 'Arm', description: 'Follow my hand', status: 'IDEA', disciplines: [], folder: 'C:/x', created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' }
const answers: Record<string, unknown> = {
  '/api/work': [], '/api/hardware/approvals': { checklist: {}, approvals: [] },
  '/api/overview': { projects: {}, system: { os: 'Windows', python: '3', disk_free_gb: 9 }, default_model: null, ai_usage: { calls: 0, tokens_in: 0, tokens_out: 0, cost_usd: null, calls_without_price: 0 } },
  '/api/projects': [project], '/api/projects/p1': project, '/api/projects/p1/tasks': [], '/api/projects/p1/artifacts': [],
  '/api/agents': [{ id: 'planner', name: 'Engineering Planner', discipline: 'Core', role: 'Plans', ready: true, phase: 2 }, { id: 'embedded_engineer', name: 'Embedded Engineer', discipline: 'Embedded', role: 'Firmware', ready: false, phase: 3 }], '/api/events?limit=8': [], '/api/events?project_id=p1': [], '/api/settings': { operator_name: '' },
  '/api/providers': [{ id: 'o', name: 'Ollama', kind: 'ollama', base_url: 'http://127.0.0.1:11434/v1', key_source: 'none' }],
  '/api/providers/health': [],
  '/api/backups': { folder: 'C:/b', files: [] }, '/api/models': [], '/api/providers/o/models': ['qwen'],
  '/api/capabilities': [{ id: 'kicad', name: 'KiCad CLI', area: 'Electronics', purpose: 'PCB', status: 'missing', version: '', path: '', help: 'winget install KiCad.KiCad' }],
}
const answer = async (url: string, init?: RequestInit) =>
  init?.method === 'POST' && url === '/api/projects' ? Response.json(project, { status: 201 }) : Response.json(answers[url] ?? { detail: 'Not found' }, { status: url in answers ? 200 : 404 })
const fetchMock = vi.fn(answer)

beforeEach(() => { fetchMock.mockReset(); fetchMock.mockImplementation(answer); vi.stubGlobal('fetch', fetchMock); localStorage.clear(); location.hash = '' })
afterEach(cleanup)

test('navigation keeps model status cached until settings change', async () => {
  location.hash = '#/projects'
  render(<App />)
  await screen.findAllByText('Choose a model')
  const count = (path: string) => fetchMock.mock.calls.filter(([url]) => url === path).length
  expect(count('/api/models')).toBe(1)
  expect(count('/api/providers')).toBe(1)
  act(() => { location.hash = '#/knowledge'; dispatchEvent(new HashChangeEvent('hashchange')) })
  expect(count('/api/models')).toBe(1)
  expect(count('/api/providers')).toBe(1)
  act(() => { dispatchEvent(new Event(MODELS_CHANGED)) })
  await vi.waitFor(() => expect(count('/api/models')).toBe(2))
  expect(count('/api/providers')).toBe(2)
})

test('token leaves the address bar and is sent with requests', async () => {
  location.hash = '#token=abc'
  await takeToken()
  expect(location.hash).toBe('#/')
  await call('/projects')
  expect(fetchMock.mock.lastCall?.[1]?.headers).toMatchObject({ Authorization: 'Bearer abc' })
})

test('server errors reach the user in plain words', async () => {
  await expect(call('/nope')).rejects.toThrow('Not found')
  fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))
  await expect(call('/projects')).rejects.toThrow('Dagsmith is not running')
  fetchMock.mockRejectedValueOnce(new DOMException('late', 'TimeoutError'))
  await expect(call('/projects')).rejects.toThrow('does not answer')
})

test('creating a project sends the form and opens the project', async () => {
  render(<App />)
  expect((await screen.findAllByText('Choose a model')).length).toBeGreaterThan(0)
  fireEvent.change(screen.getByLabelText('Project name'), { target: { value: 'Arm' } })
  fireEvent.click(screen.getByRole('button', { name: 'Create project' }))
  expect(await screen.findByRole('button', { name: 'Save changes' })).toBeTruthy()
  const post = fetchMock.mock.calls.find((c) => c[1]?.method === 'POST')
  expect(JSON.parse(post![1]!.body as string)).toEqual({ name: 'Arm', description: '', lifecycle_type: 'engineering', project_type: null, disciplines: [] })
})

test('a hybrid project sends its software type and engineering disciplines', async () => {
  render(<App />)
  fireEvent.change(await screen.findByLabelText('Project name'), { target: { value: 'Watering controller' } })
  fireEvent.change(screen.getByLabelText(/Kind of work/), { target: { value: 'hybrid' } })
  fireEvent.change(screen.getByLabelText('Software project type'), { target: { value: 'full_stack' } })
  fireEvent.change(screen.getByLabelText(/Engineering disciplines/), { target: { value: 'Electronics, Firmware' } })
  fireEvent.click(screen.getByRole('button', { name: 'Create project' }))
  await vi.waitFor(() => {
    const post = fetchMock.mock.calls.find((c) => c[1]?.method === 'POST')
    expect(post).toBeTruthy()
    expect(JSON.parse(post![1]!.body as string)).toEqual({ name: 'Watering controller', description: '', lifecycle_type: 'hybrid', project_type: 'full_stack', disciplines: ['Electronics', 'Firmware'] })
  })
})

test('missing tools are shown as not installed, with help', async () => {
  location.hash = '#/settings'
  render(<App />)
  expect(await screen.findByText('Not installed')).toBeTruthy()
  expect(screen.getByText('winget install KiCad.KiCad')).toBeTruthy()
  expect((screen.getByRole('button', { name: 'Test model' }) as HTMLButtonElement).disabled).toBe(true)
})

test('a plan shows task states, safety points and a retry button', async () => {
  const task = { id: 't', key: 'T1', agent: 'embedded_engineer', title: 'Write firmware', description: '', acceptance: 'It builds', status: 'failed', attempts: 1, note: 'Model is down', needs: ['plan'] }
  const brief = { id: 'a', type: 'InventionBrief', version: 1, author: 'intent_engine', model: 'Fake: m', state: 'proposed', created_at: project.created_at,
    content: { goal: 'Follow a hand', kind: 'invention', disciplines: [], constraints: [], assumptions: [], open_questions: ['How big?'], safety: ['Moving parts: needs guards'] } }
  fetchMock.mockImplementation(async (url: string) => Response.json(url.endsWith('/tasks') ? [task] : url.endsWith('/artifacts') ? [brief] : (answers[url] ?? null)))
  location.hash = '#/projects/p1'
  render(<App />)
  expect(await screen.findByText('Model is down')).toBeTruthy()
  expect(await screen.findByText('Moving parts: needs guards')).toBeTruthy()
  expect(screen.getByText('How big?')).toBeTruthy()
  expect(screen.getByText(/nothing in it has been tested/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await vi.waitFor(() => expect(fetchMock.mock.calls.some(([u, i]) => u === '/api/tasks/t/retry' && i?.method === 'POST')).toBe(true))
})

test('saving sends only changed fields', async () => {
  fetchMock.mockImplementation(async (url: string) => Response.json(answers[url] ?? null))
  location.hash = '#/projects/p1'
  render(<App />)
  fireEvent.change(await screen.findByLabelText('Description'), { target: { value: 'Two arms' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
  await vi.waitFor(() => expect(fetchMock.mock.calls.some(([, i]) => i?.method === 'PATCH')).toBe(true))
  expect(JSON.parse(fetchMock.mock.calls.find(([, i]) => i?.method === 'PATCH')![1]!.body as string)).toEqual({ description: 'Two arms' })
})

test('Ollama does not ask for a key, other providers do', async () => {
  const ollama = (answers['/api/providers'] as object[])[0]
  fetchMock.mockImplementation(async (url: string) => Response.json(url === '/api/providers' ? [ollama, { ...ollama, id: 'f', name: 'Free', kind: 'openai_compatible' }] : (answers[url] ?? [])))
  location.hash = '#/settings'
  render(<App />)
  expect(await screen.findByLabelText('API key for Free')).toBeTruthy()
  expect(screen.queryByLabelText('API key for Ollama')).toBeNull()
})

test('a circuit asks for your decision and sends it', async () => {
  const task = { id: 'c', key: 'T2', agent: 'electronics_engineer', title: 'Draw the circuit', description: '', acceptance: '', status: 'succeeded', attempts: 1, note: '', needs: ['plan'] }
  const circuit = { id: 'a1', task_id: 'c', type: 'CircuitDesign', version: 1, author: 'electronics_engineer', model: 'fixed rules, no AI model', state: 'static_checked', created_at: project.created_at,
    needs_decision: true, decision: null as unknown, content: { components: [{ ref: 'Q1', name: 'Transistor' }], wiring: [{ net: 'GATE', joins: ['Q1 G', 'R1 2'] }], warnings: ['Never connect both supplies'], not_covered: ['Battery'],
      checks: [{ name: 'Good rule', result: 'pass', detail: 'x' }, { name: 'Look here', result: 'warn', detail: 'y' }] } }
  const old = { ...circuit, id: 'a0', task_id: 'gone', content: { ...circuit.content, warnings: ['Old warning'] } }
  fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
    if (init?.method === 'POST') { circuit.needs_decision = false; circuit.decision = { approved: true, reason: 'Fine', at: project.created_at } }
    return Response.json(url.endsWith('/tasks') ? [task] : url.endsWith('/artifacts') ? [circuit, old] : (answers[url] ?? null))
  })
  location.hash = '#/projects/p1'
  render(<App />)
  expect(await screen.findByText('Your decision is needed')).toBeTruthy()
  expect(screen.getByText('Q1 G, R1 2')).toBeTruthy()
  expect(screen.getByText(/Not simulated, not built/)).toBeTruthy()
  expect(screen.queryByText('Old warning')).toBeNull()
  fireEvent.change(screen.getByLabelText('Note (optional)'), { target: { value: 'Fine' } })
  fireEvent.click(screen.getByRole('button', { name: 'Approve this circuit' }))
  expect(await screen.findByText(/You approved this/)).toBeTruthy()
  const post = fetchMock.mock.calls.find(([u, i]) => u === '/api/artifacts/a1/decision' && i?.method === 'POST')
  expect(JSON.parse(post![1]!.body as string)).toEqual({ approve: true, reason: 'Fine' })
})

test('a late answer for an old address never shows under the new one', async () => {
  const late: Record<string, (r: Response) => void> = {}
  fetchMock.mockImplementation((url: string) => new Promise((done) => { late[url] = done }))
  const { result, rerender } = renderHook(({ path }) => useLoad<string>(path), { initialProps: { path: '/a' } })
  rerender({ path: '/b' })
  await act(async () => late['/api/b'](Response.json('b')))
  await act(async () => late['/api/a'](Response.json('a')))
  expect(result.current.data).toBe('b')
  rerender({ path: '/c' })
  expect(result.current.data).toBeUndefined()
  fetchMock.mockImplementation(answer)
})

test('a broken address opens the command center, and the title names the page', async () => {
  location.hash = '#/%'
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Command center' })).toBeTruthy()
  expect(document.title).toBe('Command center - Dagsmith')
})

test('the menu reaches every page in order', () => {
  render(<App />)
  expect([...document.querySelectorAll('#nav a')].map((a) => `${a.textContent} ${a.getAttribute('href')}`)).toEqual(['Command center #/', 'Projects #/projects', 'Workspace #/workspace', 'Electronics #/electronics',
    'Code lab #/code', 'Microfactory #/microfactory', 'Components #/components', 'Simulation and tests #/testing', 'Knowledge #/knowledge', 'Academic #/academic', 'Agents #/agents', 'AI Copilot #/assistant', 'Safety #/safety', 'Settings #/settings'])
  expect([...document.querySelectorAll('#nav [role="group"]')].map((g) => g.querySelector('p')?.textContent)).toEqual(['Work', 'Engineering', 'Research', 'AI', 'Control'])
})

test('Escape closes the small-screen menu', () => {
  render(<App />)
  const menu = screen.getByRole('button', { name: 'Menu' })
  fireEvent.click(menu)
  expect(menu.getAttribute('aria-expanded')).toBe('true')
  fireEvent.keyDown(window, { key: 'Escape' })
  expect(menu.getAttribute('aria-expanded')).toBe('false')
})

test('Ctrl+K opens the command palette and finds a project', async () => {
  const work = [{ ...project, tasks: [{ id: 't', key: 'T1', agent: 'planner', title: 'Plan the arm', description: '', acceptance: '', status: 'running', attempts: 1, note: '', needs: [], started_at: '2026-01-01T00:00:00Z', finished_at: null }], results: [] }]
  fetchMock.mockImplementation(async (url: string) => Response.json(url === '/api/work' ? work : url === '/api/hardware/approvals' ? { approvals: [] } : (answers[url] ?? {})))
  location.hash = ''
  render(<App />)
  fireEvent.keyDown(window, { key: 'k', ctrlKey: true })
  const palette = await screen.findByRole('dialog', { name: 'Command palette' })
  expect(palette).toBeTruthy()
  fireEvent.change(screen.getByLabelText('Search commands, projects and tasks'), { target: { value: 'Plan the' } })
  const result = await within(palette).findByRole('option', { name: /Plan the arm/ })
  expect(screen.getByLabelText('Search commands, projects and tasks').getAttribute('aria-activedescendant')).toBe(result.id)
  fireEvent.click(result)
  expect(location.hash).toBe('#/projects/p1/plan')
  fireEvent.keyDown(window, { key: 'k', ctrlKey: true })
  const input = await screen.findByLabelText('Search commands, projects and tasks')
  fireEvent.keyDown(input, { key: 'Escape' })
  expect(screen.queryByRole('dialog', { name: 'Command palette' })).toBeNull()
})

test('closing the palette returns focus to the button that opened it', async () => {
  render(<App />)
  const open = screen.getByRole('button', { name: 'Open command palette' })
  open.focus()
  fireEvent.click(open)
  const input = await screen.findByLabelText('Search commands, projects and tasks')
  expect(document.activeElement).toBe(input)
  fireEvent.keyDown(input, { key: 'Escape' })
  expect(screen.queryByRole('dialog', { name: 'Command palette' })).toBeNull()
  expect(document.activeElement).toBe(open)
})
