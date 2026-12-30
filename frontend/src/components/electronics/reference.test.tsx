import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Reference } from './Reference'

const design = {
  name: 'Programmable DC power supply', summary: 'Up to 1 A.', not_covered: ['Nobody has built it.'],
  requirements: [{ id: 'R1', text: 'No mains wiring', acceptance: 'Bought adapter', checks: ['wiring'] }],
  blocks: { blocks: [{ id: 'a', name: 'Adapter', parts: ['PS1'] }, { id: 'b', name: 'Loops', parts: ['U2'] }], links: [['a', 'b', '15 V']] },
  parts: [{ id: 'pass', name: 'ST TIP122', job: 'Takes the heat', url: 'https://example.com/t.pdf', read_on: '2026-12-30', facts: [
    { what: 'Gain', value: '1000', page: '3', quote: 'DC current gain', confirmed: true }, { what: 'Safe area', value: 'Not read', page: '', quote: '', confirmed: false }] }],
  circuit: { components: [{ ref: 'R1', name: 'Resistor 820 Ω', pins: { 1: 'VCC', 2: 'BASE' } }] },
  calculations: [{ name: 'Track width', formula: 'IPC-2221', inputs: { I: '1.2 A' }, value: 0.3934, unit: 'mm', limit: '0.8 mm', result: 'pass', note: '' }, { name: 'Heat sink', formula: 'Room + P x Rth', inputs: {}, value: 69.9, unit: '°C', limit: '75 °C', result: 'warn', note: 'Measure it' }],
  bom: [{ refs: ['R1'], name: 'Resistor 820 Ω', count: 1 }], bench: [{ step: 'No power', expect: 'No short' }],
  safety: { needs_a_qualified_person: ['Anything on the mains side.', 'The first power-on.'], danger: ['If Q1 shorts, pull the adapter plug.'], risks: [{ risk: 'Heat', effect: 'Burns', measure: 'Guard' }] },
}
const build = (more: object) => ({ id: '1', created_at: '2026-12-30T10:00:00Z', state: 'done', failed: 0, seconds: 119.1, error: '', items: [], ...more })
const items = [
  { id: 'step', name: 'Load step', status: 'simulated', detail: 'All inside', measurements: [{ name: 'Dip', value: 0.2514, unit: 'V', expected: 'Below 0.5 V', passed: true }] },
  { id: 'logic', name: 'Logic', status: 'failed', detail: '1 of 2 tests passed', tests: [{ name: 'Off at the start', passed: false }, { name: 'Ramp', passed: true }] },
  { id: 'firmware', name: 'Firmware', status: 'compiled', detail: 'Not loaded', firmware: { bytes: 319520, flash: { used: 314721, of: 1310720 } } },
  { id: 'bench', name: 'Bench', status: 'not_run', detail: 'Nobody has done this yet' }]
let builds: unknown[], post: () => Response
beforeEach(() => {
  builds = []
  post = () => Response.json(build({ state: 'running' }), { status: 202 })
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => options?.method === 'POST' ? post() : Response.json(url.endsWith('/builds') ? builds : design)))
})
afterEach(() => { cleanup(); vi.useRealTimers() })
const row = (name: RegExp | string) => screen.getByRole('rowheader', { name }).closest('tr')!

test('the design is shown with its warnings, sources and gaps', async () => {
  render(<Reference name="power-supply" />)
  expect(await screen.findByText('The first power-on.')).toBeTruthy()
  expect(within(screen.getByRole('heading', { name: 'Danger' }).parentElement!).getByText('If Q1 shorts, pull the adapter plug.')).toBeTruthy()
  expect(row(/Track width/).textContent).toContain('0.3934 mm')
  expect(within(row(/Heat sink/)).getByText('Warning')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Datasheet of ST TIP122' }).getAttribute('href')).toBe('https://example.com/t.pdf')
  expect(screen.getAllByText('Not confirmed')).toHaveLength(1)
  expect(screen.getByText('Nobody has built it.')).toBeTruthy()
  expect(await screen.findByText(/No check has run yet/)).toBeTruthy()
})

test('a run shows what failed, and nothing is green', async () => {
  builds = [build({ items, failed: 1 }), build({ id: '0' })]
  render(<Reference name="power-supply" />)
  expect(await screen.findByText('1 check failed')).toBeTruthy()
  expect(row('Load step').textContent).toContain('Simulated')
  expect(row('Bench').textContent).toContain('Not run')
  expect(screen.getByText('Off at the start')).toBeTruthy()
  expect(screen.queryByText('Ramp')).toBeNull()
  expect(screen.getByText('251.4 mV')).toBeTruthy()
  expect(screen.getByText('314,721 of 1,310,720 bytes, 24 %')).toBeTruthy()
  expect(document.querySelector('.text-good')).toBeNull()
})

test('a run is started, followed to its end, and cannot be started twice', async () => {
  render(<Reference name="power-supply" />)
  await screen.findByText(/No check has run yet/)
  vi.useFakeTimers({ shouldAdvanceTime: true })
  builds = [build({ state: 'running' })]
  fireEvent.click(screen.getByRole('button', { name: 'Run all checks' }))
  expect((await screen.findByRole('button', { name: 'Running…' }) as HTMLButtonElement).disabled).toBe(true)
  builds = [build({ items: [items[0]] })]
  await vi.advanceTimersByTimeAsync(3100)
  expect(await screen.findByText(/No check failed/)).toBeTruthy()
})

test('an interrupted run and a refused start say why', async () => {
  builds = [build({ state: 'interrupted', error: 'The app stopped before this build was done' })]
  post = () => Response.json({ detail: 'A build is running already' }, { status: 409 })
  render(<Reference name="power-supply" />)
  expect((await screen.findByRole('alert')).textContent).toContain('The app stopped')
  expect(screen.queryByText(/No check failed/)).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Run all checks' }))
  expect(await screen.findByText('A build is running already')).toBeTruthy()
})

test('the Microfactory asks for its own design, checks and assumptions', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => options?.method === 'POST' ? post() : Response.json(url.endsWith('/builds') ? builds : { ...design, assumptions: ['Generic models.'] })))
  render(<Reference name="microfactory" />)
  expect(await screen.findByText('Generic models.')).toBeTruthy()
  await screen.findByText(/No check has run yet/)
  fireEvent.click(screen.getByRole('button', { name: 'Run all checks' }))
  await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([u, i]) => u === '/api/electronics/reference/microfactory/build' && i?.method === 'POST')).toBe(true))
  expect(vi.mocked(fetch).mock.calls.every(([u]) => String(u).includes('/microfactory'))).toBe(true)
})
