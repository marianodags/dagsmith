import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { WorkProvider } from '../work'
import { AgentCenter } from './AgentCenter'
import { Settings } from './Settings'

const at = '2026-01-01T00:00:00Z'
const task = (id: string, agent: string, status: string, more = {}) => ({ id, key: id, agent, title: `Task ${id}`, description: '', acceptance: 'It builds', status, attempts: 1, note: '', needs: [], started_at: at, finished_at: null, ...more })
const agent = (id: string, name: string, discipline: string, ready = true) => ({ id, name, discipline, role: `Role of ${name}`, ready, phase: 9 })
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
    '/api/capabilities': [], '/api/voice/status': { ready: false, engine: false, model: false, folder: 'C:/v', help: 'Install the speech program', max_seconds: 60, speaks: false, speaker: 'am_liam' },
  }
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockClear()
})
afterEach(cleanup)

const agentRow = async (name: string) => (await screen.findByText(name, { selector: 'th span' })).closest('tr')!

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
  expect(screen.queryByText('Writer', { selector: 'th span' })).toBeNull()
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
