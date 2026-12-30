import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { RunView, traces } from './RunView'
import { connected, Schematic } from './Schematic'
import type { Parsed, Run } from './types'
import { csv, stats, Waves, type Trace } from './Waves'

afterEach(cleanup)
const close = (got: ReturnType<typeof stats>, want: Record<string, number>) => { for (const [k, v] of Object.entries(want)) expect(got![k as 'min'], k).toBeCloseTo(v, 6) }

test('measurements are right for uneven steps, cut edges, gaps and a sweep that goes down', () => {
  close(stats([0, 1, 1, 4], [1, 1, 5, 5], 0, 4), { min: 1, max: 5, pp: 4, mean: 4, rms: Math.sqrt(19) }) // a plain mean of the points would be 3
  const ramp = { min: 2, max: 6, pp: 4, mean: 4, rms: Math.sqrt(52 / 3) } // v = x from 2 to 6
  close(stats([0, 1, 10], [0, 1, 10], 2, 6), ramp)
  close(stats([10, 1, 0], [10, 1, 0], 2, 6), ramp)
  close(stats([0, 1, 2, 3, 4], [2, 2, null, 6, 6], 0, 4), { mean: 4, max: 6 })
  const x = Array.from({ length: 2001 }, (_, i) => (i / 2000) ** 2) // a sine wave with steps that grow
  const sine = stats(x, x.map((t) => 1 + 2 * Math.sin(2 * Math.PI * t)), 0, 1)!
  expect(sine.mean).toBeCloseTo(1, 4)
  expect(sine.rms).toBeCloseTo(Math.sqrt(3), 4)
  expect(stats([0, 1], [null, 1], 0, 1)).toBeUndefined()
  expect(stats([0, 1], [1, 1], 2, 3)).toBeUndefined()
})

const x = [0, 0.001, 0.002, 0.004]
const lines: Trace[] = [{ key: 'a', name: 'v(a)', unit: 'V', x, values: [0, 1, 3, 3], reduced: null }, { key: 'b', name: 'v(a,b)', unit: 'V', x, values: [5, null, 5, 5], off: true, reduced: null }]

test('two cursors give the difference and one over the time, with the keyboard', () => {
  render(<Waves title="T" xName="time" xUnit="s" traces={lines} />)
  const chart = screen.getByRole('slider')
  fireEvent.keyDown(chart, { key: 'Home' })
  fireEvent.keyDown(chart, { key: 'b' })
  fireEvent.keyDown(chart, { key: 'End' })
  fireEvent.keyDown(chart, { key: 'ArrowLeft' })
  const read = screen.getByRole('status')
  expect(within(read).getAllByRole('row').map((r) => r.textContent)).toEqual(['At the stored point next to itABB - A', 'time0 s2 ms2 ms', 'v(a)0 V3 V3 V'])
  expect(read.textContent).toContain('1 / (B - A) = 500 Hz')
  expect(document.querySelectorAll('[data-cursor]')).toHaveLength(2)
  fireEvent.click(screen.getByRole('button', { name: 'Remove cursors' }))
  expect(document.querySelectorAll('[data-cursor]')).toHaveLength(0)
})

test('with the mouse a click puts a cursor down, and dragging zooms without moving it', () => {
  render(<Waves title="T" xName="time" xUnit="s" traces={lines} />)
  const chart = screen.getByRole('slider')
  chart.getBoundingClientRect = () => ({ left: 0, width: 720 }) as DOMRect // 74 is the first point, 708 the last
  const mouse = (clientX: number, ...what: ('pointerDown' | 'pointerMove' | 'pointerUp')[]) => what.forEach((w) => fireEvent[w](chart, { clientX, button: 0, pointerId: 1 }))
  const now = () => Number(chart.getAttribute('aria-valuenow'))
  mouse(230, 'pointerMove')
  expect(now()).toBe(0.001) // the nearest stored point
  mouse(390, 'pointerDown', 'pointerUp')
  mouse(700, 'pointerMove')
  expect(now()).toBe(0.002)
  expect((screen.getByRole('button', { name: 'Reset zoom' }) as HTMLButtonElement).disabled).toBe(true)
  mouse(74, 'pointerDown'); mouse(391, 'pointerMove', 'pointerUp')
  expect(now()).toBe(0.002)
  fireEvent.click(screen.getByText('Measurements of the part in view'))
  fireEvent.click(screen.getByRole('button', { name: 'Reset zoom' }))
  expect((screen.getByRole('button', { name: 'Reset zoom' }) as HTMLButtonElement).disabled).toBe(true)
})

test('the file has the shown part only, quotes names with a comma, and says when points were left out', () => {
  expect(csv('Run\n=1+1', lines, [0.001, 0.002], 'time', 's').split('\r\n')).toEqual([
    '# Run =1+1', '# Simulated values, not measured on a real circuit', '# time from 0.001 to 0.002 s', '# v(a) v(a,b): every point of the simulation', '"time (s)","v(a) (V)","v(a,b) (V)"', '0.001,1,', '0.002,3,5', ''])
  const other: Trace = { key: 's', name: 'Second: v(a)', unit: 'V', x: [0, 0.004], values: [7, 8], reduced: '2 of 900 points are kept' }
  const made = csv('T', [lines[0], other], [0, 0.004], 'time', 's')
  expect(made).toContain('# Second: v(a): reduced, 2 of 900 points are kept')
  expect(made.split('\r\n').slice(-6)).toEqual(['"time (s)","v(a) (V)","time (s)","Second: v(a) (V)"', '0,0,0,7', '0.001,1,0.004,8', '0.002,3,,', '0.004,3,,', ''])
  expect(csv('T', [{ ...other, reduced: undefined }], [0, 1], 'time', 's')).toContain('not known here if points were left out')
})

test('a size of 0 has no decibels, so it does not squeeze the chart', () => {
  expect(traces([1, 2], [{ name: 'v(vcc)', unit: 'dB', values: [-6000, -20] }])[0].values).toEqual([null, -20])
})

const run = (id: string, more = {}): Run => ({ id, project_id: null, name: id, example: null, at: '2026-12-29T10:00:00Z', simulator: 'ngspice', version: '47', status: 'ran', detail: '', analysis: { kind: 'dc' }, netlist: '', measurements: [],
  waveforms: { x: { name: 'V1', unit: 'V', values: [0, 1, 2] }, y: [{ name: 'v(out)', unit: 'V', values: [0, 1, 2] }] }, ...more })

test('a second run lies over the first only with a result, the same analysis and the same unit', async () => {
  const amps = run('amps', { waveforms: { ...run('x').waveforms!, x: { name: 'I1', unit: 'A', values: [0, 1, 2] } } })
  const all: Record<string, unknown> = { '/api/electronics/runs?limit=200': [run('one'), run('two'), amps, run('broken', { status: 'failed' }), run('other', { analysis: { kind: 'tran' } })], '/api/electronics/runs/two': run('two'), '/api/electronics/runs/amps': amps }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => Response.json(all[url])))
  const { rerender } = render(<RunView run={run('one')} />)
  fireEvent.click(screen.getByRole('button', { name: 'Lay another run over this one' }))
  const list = await screen.findByLabelText('Second run')
  expect(within(list).getAllByRole('option').map((o) => o.textContent!.split(',')[0])).toEqual(['None', 'two', 'amps'])
  const second = () => document.querySelector('[data-trace="Second: v(out)"]')
  fireEvent.change(list, { target: { value: 'two' } })
  await waitFor(() => expect(second()).toBeTruthy())
  fireEvent.change(list, { target: { value: 'amps' } })
  expect((await screen.findByRole('alert')).textContent).toContain('cannot lie over this run')
  expect(second()).toBeNull()
  rerender(<RunView run={run('bad', { status: 'failed', detail: 'It broke' })} />) // even when values came with it
  expect(screen.queryByRole('slider')).toBeNull()
  expect(screen.queryByRole('button', { name: /Lay another run/ })).toBeNull()
})

const parsed = {
  title: 'Divider', ground: '0', models: [], warnings: [], sha256: '',
  components: [['V1', 'in', '0'], ['R1', 'in', 'out'], ['R2', 'out', '0'], ['C9', 'far', '0']].map(([ref, a, b], line) => ({ ref, kind: 'x', value: '1', model: '', pins: { 1: a, 2: b }, line })),
  nets: [{ name: 'in', joins: ['V1.1', 'R1.1'] }, { name: 'out', joins: ['R1.2', 'R2.1'] }, { name: '0', joins: ['V1.2', 'R2.2', 'C9.2'] }, { name: 'far', joins: ['C9.1'] }],
} as unknown as Parsed

test('what touches a part or a net lights up on focus and stands there in words', () => {
  render(<Schematic parsed={parsed} onPick={() => {}} />)
  const lit = () => [...document.querySelectorAll('[data-near]')].map((e) => e.getAttribute('aria-label')!.split(',')[0]).sort()
  const net = screen.getByRole('button', { name: 'Net out' }), part = screen.getByRole('button', { name: 'Part R1, 1' })
  expect(net.getAttribute('aria-description')).toBe('Net out joins R1 pin 2 and R2 pin 1.')
  fireEvent.focus(net)
  expect(lit()).toEqual(['Net out', 'Part R1', 'Part R2'])
  expect(document.querySelector('[data-connected]')!.textContent).toBe('Net out joins R1 pin 2 and R2 pin 1.')
  fireEvent.blur(net)
  expect(lit()).toEqual([])
  fireEvent.focus(part)
  expect(lit()).toEqual(['Net in', 'Net out', 'Part R1', 'Part R2', 'Part V1'])
  expect(connected(parsed, { part: 'R2' }).text).toBe('Part R2: pin 1 on net out and pin 2 on net 0. It is joined to R1, not counting ground.')
})

test('the circuit zooms, moves with the mouse and fits its box', () => {
  render(<Schematic parsed={parsed} onPick={() => {}} />)
  const box = screen.getByRole('group', { name: 'Circuit, scrolls' }), svg = box.querySelector('svg')!, wide = () => Number(svg.getAttribute('width')), full = wide()
  fireEvent.click(screen.getByRole('button', { name: 'Zoom in on the circuit' }))
  expect(wide()).toBeCloseTo(full * 1.25)
  Object.defineProperty(box, 'clientWidth', { value: full / 2 })
  fireEvent.click(screen.getByRole('button', { name: 'Fit the circuit' }))
  expect(wide()).toBeCloseTo(full / 2)
  const by = vi.fn(); box.scrollBy = by
  fireEvent.pointerDown(svg, { button: 0, pointerId: 1, clientX: 50, clientY: 50 }); fireEvent.pointerMove(box, { clientX: 30, clientY: 40 }); fireEvent.pointerUp(box); fireEvent.pointerMove(box, { clientX: 0, clientY: 0 })
  expect(by.mock.calls).toEqual([[20, 10]])
})
