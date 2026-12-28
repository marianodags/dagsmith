import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Task } from '../api'
import { App } from '../App'
import { stage } from '../components/Progress'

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
