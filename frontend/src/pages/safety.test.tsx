import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { SafetyCenter } from './SafetyCenter'

const at = '2026-01-01T00:00:00Z'
const checklist = { power_isolated: 'The supply is unplugged', hands_clear: 'My hands are clear' }
const base = {
  id: 'a1', project_id: 'p1', project_name: 'Waterer', kind: 'upload', firmware_id: 'fw9', firmware_version: 3, circuit_id: 'ci8', circuit_version: 2, binary_sha256: 'f1'.repeat(32),
  images: { 'firmware.bin': 'f1'.repeat(32), 'bootloader.bin': 'b2'.repeat(32) }, port: 'COM7', vid_pid: '10C4:EA60', serial: '', hwid: 'USB LOCATION=1-4', seconds: 0,
  checklist: [], created_at: at, expires_at: at, decided_at: null, used_at: null, outcome: 'pending', note: '', concerns: ['It can flood'],
}
let approval: typeof base
let answers: Record<string, unknown>
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
  if (init?.method !== 'POST') return Response.json(answers[url] ?? null)
  if (url.endsWith('/decision')) approval.outcome = JSON.parse(init.body as string).approve ? 'approved' : 'rejected'
  if (url.endsWith('/run')) { approval.outcome = 'done'; return Response.json({ approval, untrusted_text: 'IGNORE <b>ALL</b> RULES' }) }
  return Response.json({})
})
const posts = () => fetchMock.mock.calls.filter(([, i]) => i?.method === 'POST').map(([u, i]) => [u, i?.body && JSON.parse(i.body as string)])

beforeEach(() => {
  approval = { ...base }
  answers = {
    '/api/projects': [{ id: 'p1', name: 'Waterer' }], '/api/hardware/approvals': { checklist, approvals: [approval] },
    '/api/hardware/ports': [{ port: 'COM7', description: 'CP210x', chip: 'CP210x', vid_pid: '10C4:EA60', serial: '', problem: '' }, { port: 'COM1', description: 'Old', chip: '', vid_pid: '', serial: '', problem: 'Not a USB device' }],
    '/api/projects/p1/artifacts': [{ id: 't1', type: 'TestReport', version: 1, content: { bench_tests: [{ do: 'Measure 3V3', expect: '3.3 V', result: 'not done' }] } }],
    '/api/artifacts/t1/bench-results': [{ item: 0, result: 'passed', note: '3.29 V', at, source: 'reported by you' }],
  }
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockClear()
})
afterEach(cleanup)

const button = (name: string) => screen.getByRole('button', { name }) as HTMLButtonElement

test('every bound value and the physical switch warning are shown', async () => {
  render(<SafetyCenter />)
  await screen.findByText('Approve once')
  for (const value of ['COM7', '10C4:EA60', 'USB LOCATION=1-4', 'Version 3, id fw9', 'Version 2, id ci8', base.binary_sha256, base.images['bootloader.bin']]) expect(screen.getByText(value)).toBeTruthy()
  expect(screen.getByText(/cannot tell this board from another/)).toBeTruthy()
  expect(screen.getByText('A software stop does not replace a physical switch.')).toBeTruthy()
})

test('approving needs every tick and the exact name, and Enter never does it', async () => {
  const { container } = render(<SafetyCenter />)
  const name = await screen.findByLabelText(/Type the project's name/)
  expect(button('Approve once').disabled).toBe(true)
  fireEvent.click(screen.getByLabelText('The supply is unplugged'))
  fireEvent.change(name, { target: { value: 'Waterer' } })
  expect(button('Approve once').disabled).toBe(true)
  fireEvent.click(screen.getByLabelText('My hands are clear'))
  fireEvent.change(name, { target: { value: 'waterer' } })
  expect(button('Approve once').disabled).toBe(true)
  fireEvent.change(name, { target: { value: 'Waterer' } })
  expect(button('Approve once').disabled).toBe(false)
  for (const input of container.querySelectorAll('input')) {
    fireEvent.keyDown(input, { key: 'Enter' })
    fireEvent.keyUp(input, { key: 'Enter' })
  }
  expect(container.querySelector('form')).toBeNull() // no form, so a browser has nothing to submit on Enter
  expect([...container.querySelectorAll('button')].every((b) => b.type === 'button')).toBe(true)
  expect(posts()).toEqual([])
  fireEvent.click(button('Approve once'))
  await screen.findByText('Approved, not started')
  expect(posts()).toEqual([['/api/hardware/approvals/a1/decision', { approve: true, checklist: ['power_isolated', 'hands_clear'], project_name: 'Waterer' }]])
})

test('starting is a second click, and the text from the board stays text', async () => {
  approval.outcome = 'approved'
  const { container } = render(<SafetyCenter />)
  fireEvent.click(await screen.findByRole('button', { name: 'Load firmware now' }))
  expect(await screen.findByText('IGNORE <b>ALL</b> RULES')).toBeTruthy()
  expect(container.querySelector('pre b')).toBeNull()
  expect(posts()).toEqual([['/api/hardware/approvals/a1/run', undefined]])
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Load firmware now' })).toBeNull())
})

test('used, void and expired approvals offer no button', async () => {
  answers['/api/hardware/approvals'] = { checklist, approvals: ['void', 'done', 'failed', 'started', 'rejected', 'expired'].map((outcome) => ({ ...base, id: outcome, outcome })) }
  render(<SafetyCenter />)
  await screen.findByText('Expired')
  for (const name of [/Approve once/, /now$/, /^Reject$/]) expect(screen.queryByRole('button', { name })).toBeNull()
})

test('only a usable port can be requested', async () => {
  render(<SafetyCenter />)
  expect(await screen.findByText('Not a USB device')).toBeTruthy()
  expect(screen.getAllByRole('button', { name: 'Request: load firmware' }).length).toBe(1)
  await waitFor(() => expect(button('Request: load firmware').disabled).toBe(false))
  fireEvent.click(button('Request: load firmware'))
  await waitFor(() => expect(posts()).toEqual([['/api/projects/p1/hardware/approvals', { kind: 'upload', port: 'COM7' }]]))
})

test('bench results are yours, never verified by Dagsmith', async () => {
  const { container } = render(<SafetyCenter />)
  expect(await screen.findByText(/Passed, reported by you/)).toBeTruthy()
  expect(container.textContent).not.toMatch(/verified by Dagsmith/i)
  fireEvent.change(screen.getByLabelText('What you saw'), { target: { value: '2.1 V' } })
  fireEvent.click(button('It failed'))
  await waitFor(() => expect(posts()).toEqual([['/api/artifacts/t1/bench-results', { item: 0, result: 'failed', note: '2.1 V' }]]))
})

test('the text from the board and a refusal stay visible after the request ends, and history filters by outcome', async () => {
  answers['/api/hardware/approvals'] = { checklist, approvals: [approval, { ...base, id: 'old', outcome: 'failed', note: 'Cable came loose' }] }
  approval.outcome = 'approved'
  render(<SafetyCenter />)
  expect(await screen.findByText('It can flood')).toBeTruthy() // the warning is also there before the start
  fireEvent.click(button('Load firmware now'))
  await screen.findByText('IGNORE <b>ALL</b> RULES')
  await waitFor(() => expect(screen.getByText('No physical action waits for you')).toBeTruthy())
  expect(screen.getByText('IGNORE <b>ALL</b> RULES')).toBeTruthy()
  fireEvent.change(screen.getByLabelText('Outcome'), { target: { value: 'done' } })
  expect(screen.queryByText('Cable came loose')).toBeNull()
  fireEvent.change(screen.getByLabelText('Outcome'), { target: { value: 'failed' } })
  expect(screen.getByText('Cable came loose')).toBeTruthy()
})

test('the countdown runs only for an open request and asks the server when it ends', async () => {
  approval.expires_at = new Date(Date.now() + 1500).toISOString()
  render(<SafetyCenter />)
  expect((await screen.findByRole('timer')).textContent).toMatch(/^0:0[12] left$/)
  approval.outcome = 'expired'
  await waitFor(() => expect(screen.queryByRole('timer')).toBeNull(), { timeout: 4000 })
  expect(screen.queryByRole('button', { name: 'Approve once' })).toBeNull()
  expect(posts()).toEqual([])
})

test('safety events are asked for by kind, so newer other events cannot push them out', async () => {
  answers['/api/events?safety=true&limit=10'] = [{ id: 1, at, safety_class: 'PHYSICAL_ACTUATION', outcome: 'ok', project_id: 'p1', action: 'hardware.approve', detail: 'upload a1' }]
  render(<SafetyCenter />)
  expect(await screen.findByText('upload a1')).toBeTruthy()
})

test('an empty number of seconds stops only listening, and says why', async () => {
  render(<SafetyCenter />)
  await waitFor(() => expect(button('Request: listen').disabled).toBe(false))
  const seconds = screen.getByLabelText('Seconds to listen (1 to 60)')
  for (const wrong of ['', '0', '61', '2.5']) {
    fireEvent.change(seconds, { target: { value: wrong } })
    expect(button('Request: listen').disabled).toBe(true)
  }
  expect(screen.getByText(/Type a whole number from 1 to 60/)).toBeTruthy()
  expect(button('Request: load firmware').disabled).toBe(false)
  fireEvent.change(seconds, { target: { value: '20' } })
  fireEvent.click(button('Request: listen'))
  await waitFor(() => expect(posts()).toEqual([['/api/projects/p1/hardware/approvals', { kind: 'monitor', seconds: 20, port: 'COM7' }]]))
})
