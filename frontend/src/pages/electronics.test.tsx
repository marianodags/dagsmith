import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { layout } from '../components/electronics/Schematic'
import { eng, read, write } from '../components/electronics/units'
import { traces } from '../components/electronics/RunView'
import { Waves } from '../components/electronics/Waves'
import { Electronics } from './Electronics'

const at = '2026-12-29T10:00:00Z', netlist = 'Divider\nV1 in 0 5\nR1 in out 10k\nR2 out 0 10k\n.end'
const parsed = {
  title: 'Divider', ground: '0', rails: [{ net: 'in', volts: 5, source: 'V1' }], models: [], parameters: {}, analyses: [], warnings: ['The model <b>X</b> is simple.'], sha256: 'ab',
  components: [{ ref: 'V1', kind: 'voltage source', value: '5', model: '', pins: { '+': 'in', '-': '0' }, line: 2 }, { ref: 'R1', kind: 'resistor', value: '10k', model: '', pins: { 1: 'in', 2: 'out' }, line: 3 }, { ref: 'R2', kind: 'resistor', value: '10k', model: '', pins: { 1: 'out', 2: '0' }, line: 4 }],
  nets: [{ name: 'in', joins: ['V1.+', 'R1.1'] }, { name: 'out', joins: ['R1.2', 'R2.1'] }, { name: '0', joins: ['V1.-', 'R2.2'] }],
}
const example = { id: 'divider', name: 'Voltage divider', group: 'basics', what: 'Two resistors halve a voltage.', netlist, analysis: { kind: 'tran', step: 1e-6, stop: 1e-3 }, measures: [{ kind: 'avg', signal: 'v(out)', name: 'Output', expected: 2.51, tolerance_percent: 1 }], formula: 'V × R2 / (R1 + R2)', assumptions: [] }
const run = {
  id: 'r1', project_id: null, name: 'Voltage divider', example: 'divider', at, simulator: 'ngspice', version: '47', status: 'ran', detail: '', analysis: example.analysis, netlist, seconds: 0.2,
  measurements: [{ name: 'Output', value: 2.5, unit: 'V', expected: 2.51, tolerance_percent: 1, result: 'pass' }], warnings: [], assumptions: ['Ideal source'], log: 'done',
  waveforms: { x: { name: 'time', unit: 's', values: [0, 0.001, 0.002] }, y: [{ name: 'v(in)', unit: 'V', values: [5, 5, 5] }, { name: 'v(out)', unit: 'V', values: [2.5, 2.5, 2.5] }, { name: 'i(v1)', unit: 'A', values: [1, 1, 1] }] },
}
const failed = { ...run, id: 'r2', name: 'Broken', status: 'failed', detail: 'Timestep too small', waveforms: null, measurements: [] }
const tool = { id: 'ngspice', name: 'ngspice', vendor: 'ngspice team', group: 'spice', priority: 1, state: 6, state_proof: 'The RC sample passed.', limitations: [], sources: [], last_check: null }

let answers: Record<string, unknown>
const sent = (path: string) => { const c = vi.mocked(fetch).mock.calls.filter(([u, i]) => u === `/api/electronics${path}` && i?.method === 'POST').at(-1); return c && JSON.parse(c[1]!.body as string) }
beforeEach(() => {
  location.hash = ''
  answers = {
    '/examples': [example], '/parse': parsed, '/runs': run, '/runs?limit=200': [run, failed, { ...run, id: 'r3', name: 'Second' }], '/runs/r1': run, '/runs/r2': failed, '/runs/r3': { ...run, id: 'r3', name: 'Second' },
    '/compare': { rows: [{ name: 'Output', unit: 'V', a: 2.5, b: 2.5, difference_percent: 0 }], same_netlist: true, same_simulator: false, notes: ['The two runs use different time steps.'] },
    '/tools': { states: ['Known', 'Found', 'Starts', 'Reads', 'Runs', 'Sample passed', 'Compared', 'Bench'], tools: [tool, { ...tool, id: 'falstad', name: 'Falstad', group: 'interactive', state: 1, state_proof: '' }] },
  }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => { const a = answers[url.replace('/api/electronics', '')]; return a instanceof Response ? a : Response.json(a ?? { detail: 'Not found' }, { status: a ? 200 : 404 }) }))
})
afterEach(cleanup)
const load = async () => { render(<Electronics />); fireEvent.click(await screen.findByRole('button', { name: /Voltage divider/ })); return screen.findByRole('button', { name: 'Run' }) }
const line = (key: string) => document.querySelector(`[data-trace="${key}"]`)!

test('one click loads an example, one click runs it, and measured stands next to expected', async () => {
  fireEvent.click(await load())
  const row = (await screen.findByRole('rowheader', { name: 'Output' })).closest('tr')!
  expect(within(row).getAllByRole('cell').map((c) => c.textContent)).toEqual(['2.5 V', '2.51 V', '±1 %', 'Agrees'])
  expect(screen.getByText(example.formula)).toBeTruthy()
  expect(screen.getByText('ngspice 47')).toBeTruthy()
  expect(screen.getByText(/Nothing here was measured on a real circuit/)).toBeTruthy()
  expect(sent('/runs')).toMatchObject({ netlist, example: 'divider', variation: null, analysis: example.analysis, measures: example.measures })
  expect(document.querySelector('[class*="good"]')).toBeNull() // green is for the bench
})

test('a failed run shows its reason and no chart', async () => {
  answers['/runs'] = { ...failed, waveforms: run.waveforms } // even if values came with it
  fireEvent.click(await load())
  expect(await screen.findByText('Timestep too small')).toBeTruthy()
  expect(screen.queryByRole('slider')).toBeNull()
  expect(screen.queryByText('Agrees')).toBeNull()
})

test('choosing a net or a part lights its lines and shows its facts, also with the keyboard', async () => {
  fireEvent.click(await load())
  await screen.findByRole('slider')
  fireEvent.click(screen.getByRole('button', { name: 'Net out' }))
  expect(['v(in)', 'v(out)', 'i(v1)'].map((k) => line(k).getAttribute('stroke-width'))).toEqual(['1.5', '3', '1.5'])
  expect(screen.getByRole('button', { name: 'R2.1' })).toBeTruthy()
  fireEvent.keyDown(screen.getByRole('button', { name: 'Part V1, 5' }), { key: 'Enter' })
  expect(['v(in)', 'v(out)', 'i(v1)'].map((k) => line(k).getAttribute('stroke-width'))).toEqual(['3', '1.5', '3'])
  expect(screen.getByRole('button', { name: 'Part V1, 5' }).getAttribute('aria-pressed')).toBe('true')
  expect(screen.getByText('V1 in 0 5')).toBeTruthy()
  expect(screen.getByText('The model <b>X</b> is simple.')).toBeTruthy() // text, never markup
})

test('another analysis has its own fields and measures', async () => {
  fireEvent.click(await load())
  fireEvent.change(screen.getByLabelText('Analysis'), { target: { value: 'ac' } })
  expect(screen.getByText('Measurements (0)')).toBeTruthy() // the old ones do not fit this axis
  fireEvent.click(screen.getByRole('button', { name: 'Add a measurement' }))
  fireEvent.change(screen.getByLabelText('What'), { target: { value: 'freq_3db' } })
  expect(screen.queryByLabelText('At (Hz)')).toBeNull()
  fireEvent.change(screen.getByLabelText(/^Signal/), { target: { value: 'v(out)' } })
  await waitFor(() => expect((screen.getByRole('button', { name: 'Run' }) as HTMLButtonElement).disabled).toBe(false))
  fireEvent.click(screen.getByRole('button', { name: 'Run' }))
  await waitFor(() => expect(sent('/runs')).toMatchObject({ analysis: { kind: 'ac', sweep: 'dec', points: 20, start: 10, stop: 1e6 }, measures: [{ kind: 'freq_3db', signal: 'v(out)' }] }))
})

test('a refused netlist says why', async () => {
  answers['/parse'] = Response.json({ detail: '.include is not allowed (line 2)' }, { status: 422 })
  render(<Electronics />)
  fireEvent.change(await screen.findByLabelText(/SPICE netlist/), { target: { value: 'x\n.include /etc/passwd' } })
  fireEvent.click(screen.getByRole('button', { name: 'Read this netlist' }))
  expect((await screen.findByRole('alert')).textContent).toContain('.include is not allowed (line 2)')
  expect(screen.queryByRole('button', { name: 'Run' })).toBeNull()
})

test('a changed netlist must be read again, a wrong number is named, and values that change are sent', async () => {
  const go = await load() as HTMLButtonElement
  fireEvent.change(screen.getByLabelText('End time (s)'), { target: { value: 'soon' } })
  fireEvent.click(go)
  expect((await screen.findByRole('alert')).textContent).toContain('End time (s): "soon" is not a number')
  expect(sent('/runs')).toBeUndefined()
  fireEvent.change(screen.getByLabelText('End time (s)'), { target: { value: '2m' } })
  fireEvent.change(screen.getByLabelText('Change part values?'), { target: { value: 'monte_carlo' } })
  fireEvent.change(screen.getByLabelText('Tolerance of R1 in percent'), { target: { value: '5' } })
  fireEvent.click(go)
  await screen.findByRole('slider')
  expect(sent('/runs')).toMatchObject({ analysis: { stop: 0.002 }, variation: { kind: 'monte_carlo', percents: { R1: 5 }, count: 50, seed: 1 } })
  fireEvent.change(screen.getByLabelText('Netlist'), { target: { value: `${netlist}\n` } })
  expect(go.disabled).toBe(true)
  expect(screen.getByText(/You changed the settings after this run/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Read the changed netlist' }))
  await waitFor(() => expect(go.disabled).toBe(false))
  fireEvent.click(go)
  await waitFor(() => expect(sent('/runs').example).toBeUndefined()) // it is not the example any more
})

test('the spread of many runs, and gain with phase', async () => {
  answers['/runs'] = { ...run, analysis: { kind: 'ac' }, waveforms: { x: { name: 'frequency', unit: 'Hz', values: [10, 100, 1000] }, y: [{ name: 'v(out)', unit: 'dB', values: [0, -3, -20], phase: [0, -45, -90] }] },
    family: { kind: 'monte_carlo', runs: [{ label: 'Run 1', values: {}, measurements: run.measurements }], summary: [{ name: 'Output', unit: 'V', min: 2.4, max: 2.6, mean: 2.5 }] } }
  fireEvent.click(await load())
  const over = await screen.findByRole('table', { name: 'Over all runs' })
  expect(within(over).getAllByRole('cell').map((c) => c.textContent)).toEqual(['2.4 V', '2.6 V', '2.5 V'])
  expect(line('v(out)') && line('v(out) phase')).toBeTruthy()
  expect((screen.getByLabelText('frequency axis') as HTMLSelectElement).value).toBe('log')
})

test('the cursor of the chart moves with the keyboard', () => {
  render(<Waves title="T" xName="time" xUnit="s" traces={[{ key: 'a', name: 'v(a)', unit: 'V', x: [0, 1, 2], values: [1, null, 3] }]} />)
  const chart = screen.getByRole('slider')
  fireEvent.keyDown(chart, { key: 'End' })
  expect(screen.getByRole('status').textContent).toContain('v(a) = 3 V')
  fireEvent.keyDown(chart, { key: 'ArrowLeft' })
  expect(screen.getByRole('status').textContent).toContain('v(a) = no value')
  fireEvent.keyDown(chart, { key: 'Home' })
  expect(screen.getByRole('status').textContent).toContain('v(a) = 1 V')
})

test('results are filtered by status, and one run shows what went in and what came out', async () => {
  const { rerender } = render(<Electronics tab="results" />)
  fireEvent.change(await screen.findByLabelText('Status'), { target: { value: 'failed' } })
  expect((await screen.findAllByRole('rowheader')).map((r) => r.textContent)).toEqual(['Broken'])
  rerender(<Electronics tab="results" item="r2" />)
  expect(await screen.findByRole('heading', { name: 'What went in' })).toBeTruthy()
  expect(screen.getByText('Timestep too small')).toBeTruthy()
  expect(screen.queryByRole('slider')).toBeNull()
})

test('two runs stand side by side with the notes', async () => {
  render(<Electronics tab="compare" item="r1" />)
  fireEvent.change(await screen.findByLabelText('Run B'), { target: { value: 'r3' } })
  expect(screen.queryByRole('option', { name: /Broken/ })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Compare' }))
  expect(await screen.findByText('The two runs use different time steps.')).toBeTruthy()
  expect(screen.getByText(/The simulators are different/)).toBeTruthy()
  expect(sent('/compare')).toEqual({ a: 'r1', b: 'r3' })
  expect(line('A: v(out)') && line('B: v(out)')).toBeTruthy()
})

test('a tool shows its state with the proof, and a teaching tool is named as one', async () => {
  render(<Electronics tab="tools" />)
  expect(await screen.findByText('6 of 8: Sample passed')).toBeTruthy()
  expect(screen.getByText('The RC sample passed.')).toBeTruthy()
  expect(screen.getByText('No proof is recorded.')).toBeTruthy()
  expect(screen.getAllByText(/Not a professional validation tool/).length).toBeGreaterThan(0)
  expect(document.querySelector('[class*="good"]')).toBeNull()
})

test('a file is made from the text that came back, with what it leaves out', async () => {
  answers['/export'] = { name: 'divider.cir', text: netlist, record: { source_format: 'spice', destination_format: 'ltspice', tool: 'Dagsmith', version: '1', warnings: [], unsupported: ['The probe'], validation: 'Read again, same parts.' } }
  const made = vi.fn(() => 'blob:x'); URL.createObjectURL = made as never; URL.revokeObjectURL = vi.fn()
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  render(<Electronics tab="results" item="r1" />)
  fireEvent.click(await screen.findByRole('button', { name: 'For LTspice' }))
  expect(await screen.findByText('The probe')).toBeTruthy()
  expect(sent('/export')).toEqual({ netlist, format: 'ltspice' })
  expect(click).toHaveBeenCalledOnce()
  click.mockRestore()
})

test('numbers are read as SPICE reads them and written back the same', () => {
  expect(['10k', '4.7u', '1meg', '1M', '-2.2n', '5', '1e-3'].map(read)).toEqual([10_000, 4.7e-6, 1e6, 1e-3, -2.2e-9, 5, 1e-3])
  expect(['', 'k', '5 volt', '1,5'].map(read)).toEqual([undefined, undefined, undefined, undefined])
  for (const n of [0, 0.001, 4.7e-6, 2.2e6, 0.047, 1.23456789, -3]) expect(read(write(n))).toBe(n)
  expect([eng(0.00472, 'V'), eng(null, 'V'), eng(-3.01, 'dB')]).toEqual(['4.72 mV', 'no value', '-3.01 dB'])
})

test('no box stands on a rail, and ground is the lowest', () => {
  const { rows, y, parts } = layout(parsed as never)
  expect(rows.at(-1)).toBe('0')
  for (const p of parts) for (const n of rows) expect(Math.abs(y(n) - p.cy)).toBeGreaterThan(22)
  expect(parts.find((p) => p.c.ref === 'R1')!.wires.map((w) => w.net)).toEqual(['in', 'out'])
})

test('the chart starts with the measured signals only, and a chosen net shows its own', () => {
  const y = ['v(a)', 'v(b)', 'v(c)', 'v(d)'].map((name) => ({ name, unit: 'V', values: [0, 1] }))
  const { rerender } = render(<Waves title="T" xName="time" xUnit="s" traces={traces([0, 1], y)} />)
  const boxes = () => screen.getAllByRole('checkbox').map((c) => (c as HTMLInputElement).checked)
  expect(boxes()).toEqual([true, true, true, false])
  const lines = document.querySelectorAll('path, polyline').length
  rerender(<Waves title="T" xName="time" xUnit="s" traces={traces([0, 1], y)} lit={(t) => t.name === 'v(d)'} />)
  expect(document.querySelectorAll('path, polyline').length).toBeGreaterThan(lines)
})
