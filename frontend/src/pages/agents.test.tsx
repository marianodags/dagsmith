import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { MODELS_CHANGED } from '../components/StatusBar'
import { WorkProvider } from '../work'
import { AgentCenter } from './AgentCenter'
import { Settings } from './Settings'

const at = '2026-01-01T00:00:00Z'
const task = (id: string, agent: string, status: string, more = {}) => ({ id, key: id, agent, title: `Task ${id}`, description: '', acceptance: 'It builds', status, attempts: 1, note: '', needs: [], started_at: at, finished_at: null, ...more })
const agent = (id: string, name: string, discipline: string, ready = true) => ({ id, name, discipline, role: `Role of ${name}`, ready, phase: 9, inputs: [] as string[], uses: [] as string[], output: 'TestReport', gate: false, tools: [] as string[], asks_ai: true, level: null as number | null })
const result = { id: 'r1', task_id: 'T1', type: 'CircuitDesign', version: 2, author: 'electronics', state: 'static_checked', created_at: at, needs_decision: false }
const provider = { id: 'o', name: 'Ollama', kind: 'ollama', base_url: 'http://127.0.0.1:11434/v1', key_source: 'none' }
const model = { role: 'default', provider_id: 'o', model: 'qwen', timeout_s: 900, max_retries: 4, price_in: null, price_out: null }
let answers: Record<string, unknown>
const fetchMock = vi.fn(async (url: string, _init?: RequestInit) => Response.json(answers[url] ?? null))
const sent = (method: string) => fetchMock.mock.calls.filter(([, i]) => i?.method === method).map(([u, i]) => [u, i?.body && JSON.parse(i.body as string)])

beforeEach(() => {
  answers = {
    '/api/agents': [agent('electronics', 'Electronics Engineer', 'Electronics'), agent('embedded', 'Embedded Engineer', 'Embedded'), agent('tester', 'Test Engineer', 'Testing'), agent('docs', 'Writer', 'Documentation')],
    '/api/work': [{ id: 'p0', name: 'Empty one', status: 'IDEA', updated_at: at, tasks: [], results: [] }, { id: 'p1', name: 'Waterer', status: 'DESIGNING', updated_at: at, results: [result],
      tasks: [task('T1', 'electronics', 'succeeded', { finished_at: at }), task('T2', 'embedded', 'running', { needs: ['T1'] }), task('T3', 'tester', 'failed', { finished_at: at, note: 'Model is down' })] }],
    '/api/hardware/approvals': { checklist: {}, approvals: [] },
    '/api/providers': [provider], '/api/models': [model], '/api/providers/o/models': ['qwen'], '/api/settings': { operator_name: '' }, '/api/backups': { folder: 'C:/b', files: [] },
    '/api/tool-checks': [], '/api/disciplines': { levels: ['Planned', 'Research and guidance', 'Analytical calculations', 'Design files', 'Simulation', 'Automated validation', 'Physically validated'],
      disciplines: [{ id: 'mechanical', name: 'Mechanical', level: 2, proof: 'Fixed formulas', limit: 'No CAD models', agents: ['tester'] }, { id: 'pcb', name: 'Circuit boards', level: 0, proof: '', limit: 'No board layout', agents: [] }] },
    '/api/capabilities': [], '/api/voice/status': { ready: false, engine: false, model: false, folder: 'C:/v', help: 'Install the speech program', max_seconds: 60, speaks: false, speaker: 'am_liam' },
  }
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockClear()
})
afterEach(cleanup)

const agentRow = async (name: string) => (await screen.findByRole('heading', { name, level: 3 })).closest('li')!

test('each agent shows its real state, task and newest result', async () => {
  render(<WorkProvider><AgentCenter /></WorkProvider>)
  await screen.findByText('1 of 3 tasks done')
  expect(within(await agentRow('Embedded Engineer')).getByText('Working')).toBeTruthy()
  expect(within(await agentRow('Embedded Engineer')).getByText('Waterer').getAttribute('href')).toBe('#/projects/p1/plan')
  expect(within(await agentRow('Embedded Engineer')).getByText(/^Runs for /)).toBeTruthy()
  expect(within(await agentRow('Test Engineer')).getByText('Last run failed')).toBeTruthy()
  expect(within(await agentRow('Writer')).getByText('Idle')).toBeTruthy()
  const made = within(await agentRow('Electronics Engineer'))
  expect(made.getByRole('link').getAttribute('href')).toBe('#/workspace/p1/r1')
  expect(made.getByText('static checked')).toBeTruthy()
  expect(screen.queryByText('Planned, not built yet')).toBeNull()
  fireEvent.change(screen.getByLabelText('State'), { target: { value: 'failed' } })
  expect(screen.queryByRole('heading', { name: 'Writer', level: 3 })).toBeNull()
  fireEvent.change(screen.getByLabelText('Search agents'), { target: { value: 'nothing like it' } })
  expect(screen.getByText('No agent fits this search.')).toBeTruthy()
})

test('a failed task is tried again from the workflow', async () => {
  render(<WorkProvider><AgentCenter /></WorkProvider>)
  fireEvent.click(await screen.findByRole('button', { name: /Task T3/ }))
  fireEvent.click(await screen.findByRole('button', { name: 'Try again' }))
  await waitFor(() => expect(sent('POST')).toEqual([['/api/tasks/T3/retry', undefined]]))
})

test('no plan and no built agent are said in words', async () => {
  answers['/api/work'] = []
  answers['/api/agents'] = [agent('later', 'Later Agent', 'Optics', false)]
  render(<WorkProvider><AgentCenter /></WorkProvider>)
  expect(await screen.findByText(/No project has a plan yet/)).toBeTruthy()
  expect(await screen.findByText('Planned, not built yet')).toBeTruthy()
})

test('saving a model keeps its time limit and extra tries', async () => {
  render(<Settings />)
  fireEvent.click(await screen.findByRole('button', { name: 'Save model' }))
  await waitFor(() => expect(sent('PUT')).toEqual([['/api/models/default', { provider_id: 'o', model: 'qwen', timeout_s: 900, max_retries: 4, price_in: null, price_out: null }]]))
})

test('removing a provider asks first, and a role can have its own model', async () => {
  render(<Settings />)
  fireEvent.click(await screen.findByRole('button', { name: 'Remove Ollama' }))
  expect(sent('DELETE')).toEqual([])
  fireEvent.click(screen.getByText('Cancel'))
  expect(screen.queryByText('Remove Ollama?')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Remove Ollama' }))
  fireEvent.click(screen.getByText('Remove provider'))
  await waitFor(() => expect(sent('DELETE')).toEqual([['/api/providers/o', undefined]]))
  await screen.findByRole('option', { name: 'Embedded Engineer' })
  fireEvent.change(screen.getByLabelText('Choose a model for one role'), { target: { value: 'embedded' } })
  expect((screen.getByRole('button', { name: 'Test model for Embedded Engineer' }) as HTMLButtonElement).disabled).toBe(true)
})

test('a row opens to show what the agent needs, uses and cannot do', async () => {
  Object.assign((answers['/api/agents'] as object[])[2], { inputs: ['FirmwarePackage'], uses: ['ResearchReport'], gate: true, tools: ['zig', 'ngspice', 'odd'], level: 2 })
  Object.assign((answers['/api/agents'] as object[])[3], { asks_ai: false })
  answers['/api/capabilities'] = [{ id: 'zig', name: 'Zig C++', status: 'available' }, { id: 'ngspice', name: 'ngspice', status: 'missing' }]
  render(<WorkProvider><AgentCenter /></WorkProvider>)
  const button = within(await agentRow('Test Engineer')).getByRole('button')
  expect(button.getAttribute('aria-expanded')).toBe('false')
  fireEvent.click(button)
  expect(button.getAttribute('aria-expanded')).toBe('true')
  const details = within(document.getElementById(button.getAttribute('aria-controls')!)!)
  for (const text of ['Firmware package', 'Research report', 'Yes, before other agents build on it', '2 of 6: Analytical calculations', 'No CAD models', 'Model is down']) expect(await details.findByText(text)).toBeTruthy()
  expect(await details.findByText('Available')).toBeTruthy()
  expect(details.getByText('Missing')).toBeTruthy()
  expect(details.getByText('odd: Not known')).toBeTruthy()
  expect(details.getByText('qwen').parentElement!.textContent).toBe('qwen, the default model')
  fireEvent.click(within(await agentRow('Writer')).getByRole('button'))
  expect(button.getAttribute('aria-expanded')).toBe('false')
  expect(await screen.findByText('Fixed rules, no AI model')).toBeTruthy()
})

test('disciplines show their level in words, and level 0 is only planned', async () => {
  render(<WorkProvider><AgentCenter /></WorkProvider>)
  expect(within((await screen.findByRole('rowheader', { name: 'Mechanical' })).closest('tr')!).getByText('2 of 6: Analytical calculations')).toBeTruthy()
  const board = within(screen.getByRole('rowheader', { name: 'Circuit boards' }).closest('tr')!)
  expect([board.getByText('Planned'), board.getByText('None yet'), board.getByText('No board layout')]).toHaveLength(3)
})

test('found, version read and tested are three different things', async () => {
  const cap = (id: string, more: object) => ({ id, name: id, area: 'Embedded', purpose: 'Builds', status: 'available', version: '', path: '', help: '', test: 'Runs a program', ...more })
  answers['/api/capabilities'] = [cap('zig', { version: '0.13', path: 'C:/zig.exe' }), cap('esp-idf', { status: 'missing', help: 'Follow the guide' }), cap('ngspice', { area: 'Electronics' }), cap('opencv', { test: '' })]
  answers['/api/tool-checks'] = [{ tool: 'ngspice', at, ok: false, version: '44', what: 'Ran a small circuit', detail: 'No answer' }]
  let answer = () => Response.json({ tool: 'zig', at, ok: true, version: '0.13', what: 'Compiled a program', detail: '' })
  const plain = fetchMock.getMockImplementation()!
  fetchMock.mockImplementation(async (url, init) => init?.method === 'POST' ? answer() : plain(url, init))
  render(<Settings />)
  const row = async (name: string) => within((await screen.findByRole('heading', { name, level: 4 })).closest('li')!)
  const zig = await row('zig')
  expect([zig.getByText('Found'), zig.getByText('Version read: 0.13'), zig.getByText('C:/zig.exe'), await zig.findByText('Never tested')]).toHaveLength(4)
  expect((await row('ngspice')).getByText(/^Test failed/)).toBeTruthy()
  expect((await row('ngspice')).getByText('Version not read')).toBeTruthy()
  const idf = await row('esp-idf')
  expect(idf.getByText('Follow the guide')).toBeTruthy()
  expect(idf.queryByRole('button')).toBeNull()
  expect((await row('opencv')).getByText('Dagsmith has no test for it yet')).toBeTruthy()
  expect((await row('opencv')).queryByRole('button')).toBeNull()
  answers['/api/tool-checks'] = [{ tool: 'zig', at, ok: true, version: '0.13', what: 'Compiled a program', detail: '' }]
  fireEvent.click(zig.getByRole('button', { name: 'Test zig' }))
  expect((zig.getByRole('button', { name: 'Testing zig' }) as HTMLButtonElement).disabled).toBe(true)
  expect(await zig.findByText(/^Test passed/)).toBeTruthy()
  expect(sent('POST')).toEqual([['/api/tools/zig/check', undefined]])
  answer = () => Response.json({ detail: 'A test of this tool is already running' }, { status: 409 })
  fireEvent.click(await zig.findByRole('button', { name: 'Test zig' }))
  expect((await zig.findByRole('alert')).textContent).toContain('already running')
  fetchMock.mockImplementation(plain)
})

test('saving a model tells the status bar', async () => {
  const heard = vi.fn()
  addEventListener(MODELS_CHANGED, heard)
  render(<Settings />)
  fireEvent.click(await screen.findByRole('button', { name: 'Save model' }))
  await waitFor(() => expect(heard).toHaveBeenCalledTimes(1))
  removeEventListener(MODELS_CHANGED, heard)
})

test('an open agent keeps its place in the list and its level is also in words', async () => {
  Object.assign((answers['/api/agents'] as object[])[0], { level: 4 })
  render(<WorkProvider><AgentCenter /></WorkProvider>)
  const names = () => within(screen.getByRole('list', { name: 'Agents' })).getAllByRole('heading', { level: 3 }).map((h) => h.textContent)
  await agentRow('Writer')
  const before = names()
  expect(within(await agentRow('Electronics Engineer')).getByText('Level 4')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Details of Test Engineer' }))
  expect(names()).toEqual(before)
})
