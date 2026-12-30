import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Artifact } from '../api'
import { CircuitDiagram, partsOf } from '../components/CircuitDiagram'
import { Proof } from '../components/Proof'
import { WorkProvider } from '../work'
import { ArtifactPanel } from './Results'
import { Workspace } from './Workspace'

const at = '2026-01-01T00:00:00Z'
const wiring = [{ net: 'GND', joins: ['PS1 -', 'U1 GND', 'Q1 S'] }, { net: 'GATE', joins: ['R1 2', 'Q1 G'] }, { net: 'PUMP_CTRL', joins: ['U1 GPIO26', 'R1 1'] }]
const content = {
  components: ['PS1', 'U1', 'Q1'].map((ref) => ({ ref, name: `Part ${ref}`, part: { PS1: '', U1: 'controller', Q1: undefined }[ref] })), wiring, warnings: ['Keep water away'], not_covered: [],
  checks: [{ name: 'Good rule', result: 'pass', detail: 'x' }, { name: 'Look here', result: 'warn', detail: 'y' }],
}
const made = (id: string, version: number, task_id: string, needs_decision = false) => ({
  id, task_id, type: 'CircuitDesign', version, author: 'electronics_engineer', model: 'fixed rules, no AI model', state: 'static_checked', created_at: at, needs_decision, decision: null, content,
}) as unknown as Artifact
const newest = made('a2', 2, 't2', true), old = made('a1', 1, 't1', true)
const research = { id: 'r1', task_id: 't0', type: 'ResearchReport', version: 1, author: 'scientific_research', model: 'm', state: 'partly_confirmed', created_at: at, needs_decision: false, decision: null, content: { sources: [], not_covered: [],
  parts: [{ id: 'controller', name: 'Board', note: '', facts: { v: { meaning: 'Runs at 3.3 V', confirmed: true, source: 'https://maker.example/a.pdf', page: 7, quote: 'VDD 3.3 V' }, ma: { meaning: 'Draws 240 mA', confirmed: false, source: 'https://maker.example/a.pdf', page: null, quote: '' } } }] } }
const task = { id: 't2', key: 'T2', agent: 'electronics_engineer', title: 'Draw the circuit', description: '', acceptance: 'Every pin is joined', status: 'succeeded', attempts: 2, note: '', needs: ['T1'], started_at: at, finished_at: at }
const broken = { ...task, id: 't3', key: 'T3', agent: 'test_engineer', title: 'Test it', status: 'failed', attempts: 1, note: 'Logic tests failed: stop', needs: ['T2'] }
const brief = { id: 'b1', type: 'InventionBrief', version: 1, author: 'intent_engine', state: 'proposed', created_at: at, needs_decision: false }
const answers: Record<string, unknown> = {
  '/api/work': [{ id: 'p1', name: 'Waterer', status: 'DESIGNING', updated_at: at, tasks: [task, broken], results: [newest, brief] },
    { id: 'p2', name: 'Arm', status: 'PLANNING', updated_at: at, tasks: [], results: [{ ...brief, id: 'b2' }] }],
  '/api/hardware/approvals': { approvals: [] }, '/api/projects/p1/artifacts': [newest, old, research], '/api/agents': [],
  '/api/events?project_id=p1&limit=200': [{ id: 1, at, action: 'tool.run', safety_class: 'BUILD_OPERATION', outcome: 'failed', detail: 'It broke', project_id: 'p1' }],
}
const fetchMock = vi.fn(async (url: string, _?: RequestInit) => Response.json(answers[url] ?? null))
beforeEach(() => { vi.stubGlobal('fetch', fetchMock); fetchMock.mockClear(); localStorage.clear() })
function Diagram() {
  const [picked, pick] = useState('')
  return <CircuitDiagram circuit={content as never} picked={picked} pick={pick} />
}
afterEach(cleanup)
const open = (result?: string) => render(<WorkProvider><Workspace project={result && 'p1'} result={result} /></WorkProvider>)

test('the diagram draws every joined pin once, also for a part that is not in the list', () => {
  const { container } = render(<Diagram />)
  const drawn = [...container.querySelectorAll('g[data-net]')].map((g) => `${g.getAttribute('data-net')} ${g.parentElement!.getAttribute('data-ref')} ${g.querySelector('text')!.textContent}`)
  expect(drawn.sort()).toEqual(wiring.flatMap((w) => w.joins.map((j) => `${w.net} ${j}`)).sort())
  expect(partsOf(content).find((p) => p.ref === 'R1')?.name).toBe('Not in the parts list')
  // Two signal pins at one height would look joined.
  const heights = [...container.querySelectorAll('circle')].map((c) => c.getAttribute('cy'))
  expect(new Set(heights).size).toBe(heights.length)
})

test('choosing a net or a part says what it joins', () => {
  render(<Diagram />)
  fireEvent.change(screen.getByLabelText('Highlight'), { target: { value: 'net GATE' } })
  expect(screen.getByText('GATE joins R1 2, Q1 G.')).toBeTruthy()
  fireEvent.change(screen.getByLabelText('Highlight'), { target: { value: 'part U1' } })
  expect(screen.getByText('U1 Part U1: GND on GND, GPIO26 on PUMP_CTRL.')).toBeTruthy()
})

test('the proof line marks one step and never a physical one', () => {
  const { container } = render(<Proof a={{ state: 'compiled' }} />)
  expect([...container.querySelectorAll('[aria-current]')].map((x) => x.textContent)).toEqual(['Compiled'])
  expect(screen.getByText('It compiled. It has never run on a board.')).toBeTruthy()
  cleanup()
  expect(render(<Proof a={{ state: 'physically_verified' }} />).container.querySelector('[aria-current]')).toBeNull()
})

test('the evidence comes before the decision buttons', () => {
  render(<ArtifactPanel a={newest} decided={async () => {}} />)
  const approve = screen.getByRole('button', { name: 'Approve this circuit' })
  for (const evidence of ['Keep water away', 'Look here', 'R1 2, Q1 G']) expect(screen.getByText(evidence).compareDocumentPosition(approve) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(approve.getAttribute('type')).toBe('button')
  expect(approve.closest('form')).toBeNull()
})

test('the list shows results of every project and filters them', async () => {
  open()
  expect(await screen.findByText('Decision waits for you')).toBeTruthy()
  const list = () => within(screen.getByRole('region', { name: 'Results' })).queryAllByRole('listitem')
  expect(list()).toHaveLength(3)
  fireEvent.change(screen.getByLabelText('Type'), { target: { value: 'InventionBrief' } })
  expect(list()).toHaveLength(2)
  fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'arm' } })
  expect(list()).toHaveLength(1)
})

test('an older version is marked and cannot be approved, even when the answer says it waits', async () => {
  open('a1')
  expect(await screen.findByText(/This is an older version/)).toBeTruthy()
  await waitFor(() => expect(screen.getByText(/belongs to an older plan/)).toBeTruthy())
  expect(screen.queryByRole('button', { name: 'Approve this circuit' })).toBeNull()
  expect(screen.getByRole('link', { name: 'Next version' }).getAttribute('href')).toBe('#/workspace/p1/a2')
  cleanup()
  open('a2')
  expect(await screen.findByRole('button', { name: 'Approve this circuit' })).toBeTruthy()
  expect(screen.queryByText(/older version/)).toBeNull()
})

test('a part chosen in one drawing is chosen in the other, and the inspector shows its facts with their source', async () => {
  open('a2')
  const flat = await screen.findByLabelText('Highlight') as HTMLSelectElement
  const solid = await screen.findByLabelText('Show in 3D', {}, { timeout: 10_000 }) as HTMLSelectElement
  const inspector = within(screen.getByRole('region', { name: 'Inspector' }))
  fireEvent.change(solid, { target: { value: 'part U1' } })
  expect(flat.value).toBe('part U1')
  expect(inspector.getByText('Runs at 3.3 V')).toBeTruthy()
  expect(inspector.getByText('VDD 3.3 V')).toBeTruthy()
  expect(inspector.getByRole('link', { name: 'Source, page 7' }).getAttribute('href')).toBe('https://maker.example/a.pdf')
  expect(inspector.getByText('Not confirmed')).toBeTruthy()
  for (const [ref, text] of [['PS1', /Any maker will do/], ['Q1', /does not record/], ['R1', 'Not in the parts list']] as const) {
    fireEvent.change(flat, { target: { value: `part ${ref}` } })
    expect(solid.value).toBe(`part ${ref}`)
    expect(inspector.getByText(text)).toBeTruthy()
  }
}, 20_000)

test('the inspector shows the task behind a result, and any other task', async () => {
  open('a2')
  const inspector = within(await screen.findByRole('region', { name: 'Inspector' }))
  expect(await inspector.findByText('Every pin is joined', { exact: false })).toBeTruthy()
  expect(inspector.getByText('Not checked automatically.')).toBeTruthy()
  expect(inspector.getByText(/Tried 2 times/)).toBeTruthy()
  fireEvent.click(within(screen.getByRole('region', { name: 'Results and tasks' })).getByRole('button', { name: /Test it/ }))
  expect(inspector.getByText('Logic tests failed: stop')).toBeTruthy()
  fireEvent.click(inspector.getByRole('button', { name: 'Try again' }))
  await waitFor(() => expect(fetchMock.mock.calls.some(([u, i]) => u === '/api/tasks/t3/retry' && i?.method === 'POST')).toBe(true))
  fireEvent.click(inspector.getByRole('button', { name: 'Back to the document' }))
  expect(inspector.queryByText('Logic tests failed: stop')).toBeNull()
})

test('areas change size with the arrow keys, close, and are remembered', async () => {
  localStorage.setItem('dagsmith-desk', '{"left":{"size":"x"},"right":7,"bottom":{"open":true}}') // nonsense is ignored
  open('a2')
  await screen.findByRole('region', { name: 'Inspector' })
  const size = (name: string) => screen.getByRole('separator', { name, hidden: true })
  const now = (name: string) => size(name).getAttribute('aria-valuenow')
  expect([now('Size of results and tasks'), now('Size of inspector')]).toEqual(['256', '288'])
  fireEvent.keyDown(size('Size of results and tasks'), { key: 'ArrowRight' })
  fireEvent.keyDown(size('Size of inspector'), { key: 'ArrowRight' })
  fireEvent.keyDown(size('Size of activity, tests, errors and history'), { key: 'End' })
  fireEvent.click(screen.getByRole('button', { name: 'Results and tasks' }))
  cleanup()
  open('a2')
  await screen.findByRole('region', { name: 'Inspector' })
  expect([now('Size of inspector'), now('Size of activity, tests, errors and history')]).toEqual(['272', '480'])
  const left = screen.getByRole('button', { name: 'Results and tasks' })
  expect(left.getAttribute('aria-expanded')).toBe('false')
  expect(screen.queryByRole('separator', { name: 'Size of results and tasks', hidden: true })).toBeNull()
  fireEvent.click(left)
  expect(now('Size of results and tasks')).toBe('272')
})

test('the lower area keeps failures and every version, and a project opens without a result', async () => {
  render(<WorkProvider><Workspace project="p2" /></WorkProvider>) // it has no drawing yet
  expect(await screen.findByText(/No plan yet/)).toBeTruthy()
  expect(screen.queryByRole('region', { name: 'Inspector' })).toBeNull()
  cleanup()
  render(<WorkProvider><Workspace project="p1" /></WorkProvider>)
  expect(await screen.findByRole('tab', { name: 'Circuit design' })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: /activity, tests, errors and history/i }))
  fireEvent.click(await screen.findByRole('tab', { name: /^Errors/ }))
  expect(await screen.findByText('It broke')).toBeTruthy()
  expect(screen.getByText('Logic tests failed: stop')).toBeTruthy()
  fireEvent.click(screen.getByRole('tab', { name: /^History/ }))
  expect(screen.getAllByRole('link', { name: 'Circuit design' }).map((x) => x.getAttribute('href'))).toEqual(['#/workspace/p1/a2', '#/workspace/p1/a1'])
})

test('a result shows checked quotes of your library, and says what was left out', () => {
  const library = { read: ['pump.pdf'], quotes: [{ document_id: 'd', title: 'pump.pdf', page: 4, quote: 'uses 500 mA', used_for: 'It sets the fuse' }], dropped: 1 }
  const { rerender } = render(<ArtifactPanel a={{ ...newest, made_with: { inputs: {}, tools: [], library } } as Artifact} decided={async () => {}} />)
  screen.getByText('“uses 500 mA”')
  screen.getByText('pump.pdf, page 4')
  screen.getByText('It sets the fuse')
  screen.getByText('1 quote was left out: the words are not in the document.')
  rerender(<ArtifactPanel a={{ ...newest, made_with: { inputs: {}, tools: [], library: { read: ['pump.pdf'], quotes: [], dropped: 0 } } } as Artifact} decided={async () => {}} />)
  screen.getByText('The model saw passages of your documents, but no quote of it was kept.')
  rerender(<ArtifactPanel a={newest} decided={async () => {}} />)
  expect(screen.queryByText('Quotes from your library')).toBeNull()
})
