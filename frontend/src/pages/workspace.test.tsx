import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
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
  components: ['PS1', 'U1', 'Q1'].map((ref) => ({ ref, name: `Part ${ref}` })), wiring, warnings: ['Keep water away'], not_covered: [],
  checks: [{ name: 'Good rule', result: 'pass', detail: 'x' }, { name: 'Look here', result: 'warn', detail: 'y' }],
}
const made = (id: string, version: number, task_id: string, needs_decision = false) => ({
  id, task_id, type: 'CircuitDesign', version, author: 'electronics_engineer', model: 'fixed rules, no AI model', state: 'static_checked', created_at: at, needs_decision, decision: null, content,
}) as unknown as Artifact
const newest = made('a2', 2, 't2', true), old = made('a1', 1, 't1', true)
const brief = { id: 'b1', type: 'InventionBrief', version: 1, author: 'intent_engine', state: 'proposed', created_at: at, needs_decision: false }
const answers: Record<string, unknown> = {
  '/api/work': [{ id: 'p1', name: 'Waterer', status: 'DESIGNING', updated_at: at, tasks: [{ id: 't2', status: 'succeeded' }], results: [newest, brief] },
    { id: 'p2', name: 'Arm', status: 'PLANNING', updated_at: at, tasks: [], results: [{ ...brief, id: 'b2' }] }],
  '/api/hardware/approvals': { approvals: [] }, '/api/projects/p1/artifacts': [newest, old],
}
const fetchMock = vi.fn(async (url: string, _?: RequestInit) => Response.json(answers[url] ?? null))
beforeEach(() => { vi.stubGlobal('fetch', fetchMock); fetchMock.mockClear() })
afterEach(cleanup)
const open = (result?: string) => render(<WorkProvider><Workspace project={result && 'p1'} result={result} /></WorkProvider>)

test('the diagram draws every joined pin once, also for a part that is not in the list', () => {
  const { container } = render(<CircuitDiagram circuit={content as never} />)
  const drawn = [...container.querySelectorAll('g[data-net]')].map((g) => `${g.getAttribute('data-net')} ${g.parentElement!.getAttribute('data-ref')} ${g.querySelector('text')!.textContent}`)
  expect(drawn.sort()).toEqual(wiring.flatMap((w) => w.joins.map((j) => `${w.net} ${j}`)).sort())
  expect(partsOf(content).find((p) => p.ref === 'R1')?.name).toBe('Not in the parts list')
  // Two signal pins at one height would look joined.
  const heights = [...container.querySelectorAll('circle')].map((c) => c.getAttribute('cy'))
  expect(new Set(heights).size).toBe(heights.length)
})

test('choosing a net or a part says what it joins', () => {
  render(<CircuitDiagram circuit={content as never} />)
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
