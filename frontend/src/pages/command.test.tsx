import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Task } from '../api'
import { App } from '../App'
import { stage } from '../components/Progress'
import { MODELS_CHANGED } from '../components/StatusBar'

const at = '2026-01-01T00:00:00Z'
const task = (id: string, status: Task['status'], more: Partial<Task> = {}): Task => (
  { id, key: id, agent: 'planner', title: `Task ${id}`, description: '', acceptance: '', status, attempts: 1, note: '', needs: [], started_at: null, finished_at: null, ...more })
const project = (id: string, name: string, more = {}) => ({ id, name, description: '', status: 'PLANNING', disciplines: [], folder: 'C:/x', created_at: at, updated_at: at, ...more })
const circuit = { id: 'r1', task_id: 'a', type: 'CircuitDesign', version: 2, author: 'electronics_engineer', state: 'static_checked', created_at: at, needs_decision: true }

let answers: Record<string, unknown>
beforeEach(() => {
  answers = {
    '/api/work': [
      { id: 'p1', name: 'Pump', status: 'AWAITING_APPROVAL', updated_at: at, results: [circuit], tasks: [task('a', 'succeeded'), task('b', 'failed', { note: 'Model is down' })] },
      { id: 'p2', name: 'Arm', status: 'PLANNING', updated_at: at, results: [], tasks: [task('c', 'succeeded'), task('d', 'running', { started_at: new Date(Date.now() - 125_000).toISOString() }), task('e', 'pending')] },
    ],
    '/api/hardware/approvals': { approvals: [{ id: 'h', project_id: 'p1', project_name: 'Pump', kind: 'upload', outcome: 'pending', expires_at: at }] },
    '/api/overview': { projects: {}, system: { os: 'Windows', python: '3', disk_free_gb: 9 }, default_model: 'Ollama: qwen', ai_usage: { calls: 3, tokens_in: 0, tokens_out: 0, cost_usd: null, calls_without_price: 0 } },
    '/api/events?limit=8': [{ id: 1, at, action: 'tool.run', safety_class: '', outcome: 'failed', detail: 'compile: exit code 1', project_id: 'p1' }],
    '/api/agents': [{ id: 'planner', name: 'Engineering Planner', discipline: 'Core', role: 'Plans', ready: true, phase: 2 }],
    '/api/settings': { operator_name: 'Ana' }, '/api/models': [], '/api/providers': [],
    '/api/projects?archived=false': [project('p1', 'Pump', { description: 'Waters plants', disciplines: ['Electronics'] }), project('p2', 'Arm', { disciplines: ['Robotics'] })],
  }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => Response.json(answers[url] ?? null)))
  localStorage.clear()
  location.hash = '#/'
})
afterEach(cleanup)

const panel = async (title: string) => within((await screen.findByRole('heading', { name: title })).closest('section')!)

test('the top bar says Nothing only when nothing needs you', async () => {
  const work = (tasks: Task[], results: unknown[] = []) => [{ id: 'p1', name: 'Pump', status: 'PLANNING', updated_at: at, results, tasks }]
  const audit = (version: number, state: string) => ({ ...circuit, id: `x${version}`, type: 'AuditReport', version, state, needs_decision: false, created_at: `2026-01-0${version}T00:00:00Z` })
  answers['/api/hardware/approvals'] = { approvals: [] }
  for (const [value, says] of [
    [work([task('b', 'failed')]), 'Problems to look at'], [work([task('b', 'blocked')]), 'Problems to look at'],
    [work([task('b', 'succeeded')], [audit(1, 'audited_on_paper'), audit(2, 'problems_found')]), 'Problems to look at'],
    [work([task('b', 'succeeded')], [audit(1, 'problems_found'), audit(2, 'audited_on_paper')]), 'Nothing'],
  ] as const) {
    answers['/api/work'] = value
    render(<App />)
    const bar = within(await screen.findByLabelText('System status'))
    expect(await bar.findByText(says)).toBeTruthy()
    cleanup()
  }
})

test('the command center shows what waits, what runs and what failed', async () => {
  render(<App />)
  const waits = await panel('Needs your attention')
  expect(waits.getByText('Circuit design needs your decision')).toBeTruthy()
  expect(waits.getByRole('link', { name: 'Look at the design' }).getAttribute('href')).toBe('#/projects/p1/design')
  expect(waits.getByText('Load firmware: needs your decision')).toBeTruthy()
  expect(waits.getByText('Pump: Model is down')).toBeTruthy()
  // The project with running work comes first, even when another one is first in the list.
  const active = await panel('Active project')
  expect(active.getByRole('link', { name: 'Arm' })).toBeTruthy()
  expect(active.getByText('1 of 3 tasks done')).toBeTruthy()
  expect(active.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('1')
  expect((await panel('Agents working now')).getByText('2 min')).toBeTruthy()
  expect((await panel('Recent results')).getByText('static checked')).toBeTruthy()
  expect(await screen.findByText('Program run, failed')).toBeTruthy()
  expect(screen.getByText('Start an invention').closest('details')!.open).toBe(false)
  fireEvent.click(active.getByRole('button', { name: /Task d/ }))
  expect(location.hash).toBe('#/projects/p2/plan')
})

test('with no projects the form is open and nothing waits', async () => {
  answers['/api/work'] = []
  answers['/api/hardware/approvals'] = { approvals: [] }
  render(<App />)
  expect(await screen.findByText('Nothing waits for you')).toBeTruthy()
  expect(screen.getByText('Start an invention').closest('details')!.open).toBe(true)
})

test('projects can be searched and filtered', async () => {
  location.hash = '#/projects'
  render(<App />)
  expect(await screen.findByRole('link', { name: 'Pump' })).toBeTruthy()
  fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'WATERS' } })
  expect(screen.queryByRole('link', { name: 'Arm' })).toBeNull()
  fireEvent.change(screen.getByLabelText('Discipline'), { target: { value: 'robotics' } })
  expect(screen.getByText('No project matches.')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Clear search and filters' }))
  expect(screen.getByRole('link', { name: 'Pump' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Arm' })).toBeTruthy()
})

test('the stage names what stops a plan', () => {
  expect(stage({ tasks: [], results: [] })).toBe('No plan yet')
  expect(stage({ tasks: [task('a', 'failed'), task('b', 'blocked')], results: [] })).toBe('Failed: Task a')
  expect(stage({ tasks: [task('a', 'succeeded'), task('b', 'blocked', { note: 'You rejected: Task a' })], results: [] })).toBe('You rejected: Task a')
  expect(stage({ tasks: [task('a', 'succeeded')], results: [] })).toBe('All tasks done')
})

test('an audit with problems and blocked work need attention, and only the newest audit counts', async () => {
  const audit = (id: string, state: string, created_at: string) => ({ ...circuit, id, type: 'AuditReport', state, created_at, needs_decision: false })
  answers['/api/work'] = [
    { id: 'p1', name: 'Pump', status: 'BLOCKED', updated_at: at, results: [audit('bad', 'problems_found', '2026-01-02T00:00:00Z'), audit('old', 'audited_on_paper', at)],
      tasks: [task('a', 'blocked', { note: 'You rejected: Task z' }), task('b', 'blocked', { note: 'Waiting for: Task a' })] },
    { id: 'p2', name: 'Arm', status: 'COMPLETED', updated_at: at, results: [audit('fine', 'audited_on_paper', '2026-01-02T00:00:00Z'), audit('fixed', 'problems_found', at)], tasks: [task('c', 'succeeded')] },
  ]
  render(<App />)
  const waits = await panel('Needs your attention')
  expect(waits.getAllByText('The audit found problems')).toHaveLength(1)
  expect(waits.getByRole('link', { name: 'Read the audit' }).getAttribute('href')).toBe('#/workspace/p1/bad')
  expect(waits.getByText('2 tasks are blocked')).toBeTruthy()
  expect(waits.getByText('Pump: You rejected: Task z')).toBeTruthy()
})

test('latest checks say what they prove, and unknown numbers are not invented', async () => {
  answers['/api/work'] = [{ id: 'p1', name: 'Pump', status: 'TESTING', updated_at: at, tasks: [task('a', 'running'), task('b', 'pending')], results: [{ ...circuit, id: 's', type: 'SimulationReport', state: 'logic_simulated', needs_decision: false }] }]
  render(<App />)
  const checks = await panel('Latest checks')
  expect(checks.getByText(/ran against invented soil/)).toBeTruthy()
  expect(checks.getByRole('link', { name: 'Open Simulation report, version 2' }).getAttribute('href')).toBe('#/workspace/p1/s')
  expect(checks.getAllByText('None yet')).toHaveLength(2)
  const agents = await panel('Agents working now')
  expect(agents.getByText('Running 1')).toBeTruthy()
  expect(agents.getByText('Waiting 1')).toBeTruthy()
  expect(agents.getByText('Failed 0')).toBeTruthy()
  expect(await agents.findByText('Idle agents: 0 of 1')).toBeTruthy()
  expect((await panel('System')).queryByText(/^\d+ of \d+$/)).toBeNull() // the tools have not answered
  cleanup()
  answers['/api/capabilities'] = [{ id: 'a', status: 'available' }, { id: 'b', status: 'missing' }]
  render(<App />)
  expect(await (await panel('System')).findByText('1 of 2')).toBeTruthy()
})

test('a task that starts and fails between two looks is reported once', async () => {
  const work = (status: Task['status'], attempts: number) => [{ id: 'p1', name: 'Pump', status: 'PLANNING', updated_at: at, results: [], tasks: [task('b', status, { attempts })] }]
  const look = () => act(async () => { document.dispatchEvent(new Event('visibilitychange')) })
  const said = () => screen.queryAllByText('Pump: Task b failed').length
  answers['/api/work'] = work('pending', 0)
  render(<App />)
  await panel('Agents working now')
  answers['/api/work'] = work('failed', 1)
  await look()
  await vi.waitFor(() => expect(said()).toBe(1))
  await look()
  expect(said()).toBe(1)
  answers['/api/work'] = work('failed', 2) // tried again, and failed again
  await look()
  await vi.waitFor(() => expect(said()).toBe(2))
})

test('the status bar follows a model that was changed on the same page', async () => {
  const model = { role: 'default', provider_id: 'o', model: 'qwen' }
  answers['/api/models'] = [model]
  render(<App />)
  const bar = within(await screen.findByLabelText('System status'))
  expect(await bar.findByText('qwen')).toBeTruthy()
  answers['/api/models'] = [{ ...model, model: 'llama' }]
  act(() => { dispatchEvent(new Event(MODELS_CHANGED)) })
  expect(await bar.findByText('llama')).toBeTruthy()
})

test('project actions show lifecycle and open the assistant with project context', async () => {
  answers['/api/work'] = [{ id: 'p1', name: 'Pump', status: 'PLANNING', lifecycle_type: 'hybrid', project_type: 'web_app',
    disciplines: ['Electronics'], updated_at: at, tasks: [task('a', 'pending')], results: [] }]
  answers['/api/projects'] = [project('p1', 'Pump')]
  render(<App />)
  expect((await panel('Recent projects')).getByText(/Hybrid, Web app.*Electronics/)).toBeTruthy()
  const link = (await panel('Project actions')).getByRole('link', { name: 'Ask about this project' })
  expect(link.getAttribute('href')).toBe('#/assistant/p1')
  location.hash = '#/assistant/p1'
  dispatchEvent(new HashChangeEvent('hashchange'))
  await vi.waitFor(() => expect((screen.getByLabelText('Project') as HTMLSelectElement).value).toBe('p1'))
})

test('system status uses recorded provider and tool observations', async () => {
  answers['/api/models'] = [{ role: 'default', provider_id: 'o', model: 'local' }]
  answers['/api/providers/health'] = [{ id: 'o', reachable: null, key_refused: false }]
  answers['/api/capabilities'] = [{ id: 'docker', status: 'missing' }]
  render(<App />)
  const system = await panel('System')
  expect(await system.findByText('Not checked yet')).toBeTruthy()
  expect(system.getByText('missing')).toBeTruthy()
  expect(system.getByText(/Docker discovery does not verify/)).toBeTruthy()
})

test('unplanned projects link to setup and unavailable assistant projects are reported', async () => {
  answers['/api/work'] = [{ id: 'p1', name: 'Pump', status: 'IDEA', updated_at: at, tasks: [], results: [] }]
  answers['/api/projects'] = [project('p1', 'Pump')]
  render(<App />)
  expect((await panel('Project actions')).getByRole('link', { name: 'Continue setup for Pump' }).getAttribute('href')).toBe('#/projects/p1')
  location.hash = '#/assistant/missing'
  dispatchEvent(new HashChangeEvent('hashchange'))
  expect(await screen.findByText(/This project is unavailable/)).toBeTruthy()
  expect((screen.getByLabelText('Project') as HTMLSelectElement).value).toBe('')
})
