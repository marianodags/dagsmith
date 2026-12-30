import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { WorkProvider } from '../work'
import { Microfactory } from './Microfactory'

const at = '2026-12-30T10:00:00Z'
const design = {
  name: 'Microfactory', summary: 'It sorts.', not_covered: ['Nothing was built'], colors: ['red', 'green'], shapes: ['disc', 'square'], faults: { stall: 'The belt is stuck' }, states: ['IDLE', 'FAULT'], max_seconds: 90,
  requirements: [{ id: 'R1', text: 'Notice an object', acceptance: 'Counted once', shown_by: ['normal'] }], subsystems: [], messages: [], decisions: [], facts: [], calculations: [],
  codes: [{ code: 'E_STALL', meaning: 'The belt does not move', action: 'Free the belt' }], geometry: { entry: 30, camera: 200, end: 430, size: 24, bins: { red: 30, unknown: 150 } }, scenarios: [{ id: 'F06', name: 'Belt stalled', expect: 'Stop' }],
}
const fields = ['t', 'state', 'code', 'speed', 'motor', 'angle', 'chute', 'entry', 'bins', 'supply', 'stopped', 'ready', 'link', 'camera', 'faults', 'items', 'counts', 'recorded', 'fault_count']
const frame = (t: number, state: string, code: string, speed: number) => [t, state, code, speed, speed > 0, 30, 30, 3000, [3000, 3000], 12000, false, false, true, true, code ? ['stall'] : [], [[1, 'red', 'disc', 60, 'belt']], { red: 2, unknown: 0 }, 2, code ? 1 : 0]
const line = { id: 'r1', project_id: null, kind: 'run', name: 'F06 Belt stalled', scenario: 'F06', at, took: 0.1, summary: { put_in: 1, waiting: 0, recorded: 2, in_the_right_bin: 1, unknown_bin: 0, faults: 1, per_minute: null, seconds: 2, seed: 1 } }
const run = { ...line, result: { seconds: 2, trace_fields: fields, trace: [frame(0, 'TRANSPORTING', '', 120), frame(0.05, 'FAULT', 'E_STALL', 0)], looks: [], log: [{ t: 0, who: 'feeder', kind: 'object', text: 'A red disc was put on the belt' }, { t: 0.05, who: 'controller', kind: 'fault', text: 'E_STALL: stuck' }] } }
const check = { ...line, id: 'c1', kind: 'check', name: 'All fault scenarios', scenario: null, summary: { passed: 0, of: 1 },
  result: { scenarios: [{ id: 'F06', name: 'Belt stalled', expect: 'Stop', passed: false, checks: [{ name: 'It stood still', passed: false }], codes: ['E_STALL'], noticed_after_s: 0.4, action: 'Free the belt.', log: [] }], requirements: [{ id: 'R1', text: 'Notice an object', shown_by: ['normal'], state: 'failed' }] } }
let answers: Record<string, unknown>
beforeEach(() => {
  localStorage.setItem('dagsmith-motion', 'off')
  answers = { 'GET /microfactory/design': design, 'GET /microfactory/runs': [check, line], 'GET /microfactory/runs/r1': run, 'GET /microfactory/runs/c1': check, 'POST /microfactory/runs': run, 'GET /hardware/approvals': { approvals: [] },
    'GET /work': [{ id: 'p1', name: 'Microfactory', status: 'PLANNING', updated_at: at, results: [], tasks: [{ id: 't', key: 'T1', agent: 'systems_engineer', title: 'Trace it', status: 'failed', note: 'No part fits', needs: ['T0'], attempts: 1 }] }] }
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => Response.json(answers[`${init.method ?? 'GET'} ${url.replace('/api', '')}`] ?? null)))
})
afterEach(() => { cleanup(); localStorage.clear(); vi.unstubAllGlobals() })
const open = (tab?: string, item?: string) => render(<WorkProvider><Microfactory tab={tab} item={item} /></WorkProvider>)

test('the machine shows the stored state at the chosen moment, and says that it is simulated', async () => {
  open()
  expect(await screen.findByText('Transporting')).toBeTruthy() // no motion wanted: it waits at the start
  expect(screen.getByText('Simulated. No real machine')).toBeTruthy()
  expect(screen.getByText('120 mm/s')).toBeTruthy()
  expect(screen.queryByText(/E_STALL: stuck/)).toBeNull()
  fireEvent.change(screen.getByRole('slider'), { target: { value: '1' } })
  expect(screen.getByText('Fault')).toBeTruthy()
  expect(screen.getByText('The belt does not move. Free the belt. Only a person can end this.')).toBeTruthy()
  expect(screen.getByText(/E_STALL: stuck/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Play again' }))
  await act(async () => { await new Promise((r) => setTimeout(r, 80)) })
  expect(screen.getByText('Fault')).toBeTruthy()
})

test('your own run sends exactly the events you made', async () => {
  open()
  fireEvent.change(await screen.findByLabelText('What happens'), { target: { value: 'own' } })
  fireEvent.change(screen.getByLabelText('Action'), { target: { value: 'fault' } })
  fireEvent.click(screen.getByRole('button', { name: 'Add' }))
  fireEvent.click(screen.getByRole('button', { name: 'Run the twin' }))
  await waitFor(() => expect(location.hash).toBe('#/microfactory/machine/r1'))
  const sent = vi.mocked(fetch).mock.calls.find(([, i]) => i?.method === 'POST')!
  expect(JSON.parse(sent[1]!.body as string)).toEqual({ events: [{ at: 1, do: 'object', color: 'red', shape: 'disc' }, { at: 3, do: 'fault', fault: 'stall' }], seconds: 20, project_id: 'p1' })
})

test('a fault that did not hold is said plainly', async () => {
  open('faults')
  expect(await screen.findByText('0 of 1 held in the twin')).toBeTruthy()
  expect(screen.getAllByText('Did not hold').length).toBeGreaterThan(0)
  expect(screen.getByText('Failed')).toBeTruthy()
})

test('agents show their real task state', async () => {
  open('team')
  expect(await screen.findByText('Trace it')).toBeTruthy()
  expect(screen.getByText('No part fits')).toBeTruthy()
})
