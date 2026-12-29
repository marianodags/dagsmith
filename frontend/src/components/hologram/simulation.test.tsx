import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { StrictMode } from 'react'
import * as THREE from 'three'
import { afterEach, expect, test, vi } from 'vitest'
import type { Stage } from './stage'
import { SimulationView, type Scenario, type Simulation } from '../../pages/SimulationViews'
import SimulationHologram, { build, nextRun, timeline, valuesAt } from './SimulationHologram'

const s: Scenario = {
  id: 'normal', title: 'Normal', hours: 2, runs: 2, pump_s: 60, longest_s: 30, water_ml: 50, end: 'LOCKED', properties: [],
  series: [
    { t_s: 3000, moisture: 34, reading: 34, pump_s: 0 }, { t_s: 6000, moisture: 40, reading: 38, pump_s: 30 },
    { t_s: 9000, moisture: 39, reading: null, pump_s: 0 }, { t_s: 12000, moisture: 38, reading: 38, pump_s: 30 }, { t_s: 15000, moisture: 37, reading: 37, pump_s: 0 },
  ],
}
afterEach(() => { cleanup(); vi.useRealTimers() })

test('the values belong to the stretch before the point', () => {
  expect(valuesAt(s, 0)).toMatchObject({ stretch: 3000, ran: false, water: false, end: null })
  expect(valuesAt(s, 1)).toMatchObject({ stretch: 3000, pump_s: 30, ran: true, water: true, end: null })
  expect(valuesAt(s, 2)).toMatchObject({ reading: null, ran: false })
  expect(valuesAt(s, 4).end).toBe('locked')
})

test('no water moves from a blocked pump or an empty tank', () => {
  expect(valuesAt({ ...s, water_ml: 0 }, 1)).toMatchObject({ ran: true, water: false })
  expect(valuesAt(s, 1, 100).water).toBe(true)
  expect(valuesAt(s, 3, 100)).toMatchObject({ ran: true, water: false }) // the first 30 s at 100 mL/min moved all 50 mL
})

test('the next run, and a replay of 20 seconds that is slower where the pump ran', () => {
  expect([0, 1, 3].map((i) => nextRun(s.series, i))).toEqual([1, 3, -1])
  const ends = timeline(s.series)
  expect(ends[4]).toBeCloseTo(20)
  expect(ends[1] - ends[0]).toBeGreaterThan(ends[0])
})

test('in 3D the pump turns only while playing a stretch where it ran, and drops need moved water', () => {
  const scene = new THREE.Scene()
  let frame = (_: number) => {}
  const stage = { scene, camera: new THREE.PerspectiveCamera(), onFrame: (run) => { frame = run; return () => {} }, play: () => {}, draw: () => {} } as Partial<Stage> as Stage
  const paint = build(stage, document.createElement('div'), new Map())
  const rotor = scene.getObjectByName('rotor')!, drops = scene.children.find((o) => o.type === 'Group' && !o.userData.id)!
  const turned = (v: ReturnType<typeof valuesAt>, playing: boolean) => { const was = rotor.rotation.z; paint(v, playing, ''); frame(0.1); return rotor.rotation.z !== was }
  expect(scene.getObjectByName('water')!.visible).toBe(false)
  expect([turned(valuesAt(s, 0), true), drops.visible]).toEqual([false, false])
  expect([turned(valuesAt(s, 1), false), drops.visible]).toEqual([false, true])
  expect([turned(valuesAt(s, 1), true), drops.visible]).toEqual([true, true])
  expect([turned(valuesAt({ ...s, water_ml: 0 }, 1), true), drops.visible]).toEqual([true, false])
})

const slider = () => screen.getByRole('slider', { name: 'Time in the replay' }) as HTMLInputElement
const press = (name: string) => fireEvent.click(screen.getByRole('button', { name }))

test('without WebGL there is a sentence, and the controls still work', () => {
  render(<StrictMode><SimulationHologram s={s} /></StrictMode>)
  screen.getByText(/3D is not available/)
  screen.getByText(/not a real plant, not to scale and not a circuit simulation/)
  press('Next pump run')
  expect(slider().value).toBe('1')
  expect(slider().getAttribute('aria-valuetext')).toBe('100 min of 4.2 h, pump 30 s in these 50 min')
  fireEvent.change(slider(), { target: { value: '2' } })
  expect(screen.getByText('no reading').className).toContain('text-bad')
  expect(screen.queryByText('locked')).toBeNull()
  press('Next pump run')
  expect((screen.getByRole('button', { name: 'Next pump run' }) as HTMLButtonElement).disabled).toBe(true)
  fireEvent.change(screen.getByLabelText('Look at'), { target: { value: 'pump' } })
  screen.getByText('The pump ran 30 s in these 50 min.')
  fireEvent.change(slider(), { target: { value: '4' } })
  screen.getByText('The pump was off in these 50 min.')
  screen.getByText('locked')
})

test('it plays only when asked, stops at the end and starts again from there', () => {
  vi.useFakeTimers()
  render(<SimulationHologram s={s} />)
  act(() => { vi.advanceTimersByTime(5000) })
  expect(slider().value).toBe('0')
  press('Play')
  act(() => { vi.advanceTimersByTime(3000) })
  expect(slider().value).toBe('1')
  press('Pause')
  act(() => { vi.advanceTimersByTime(20000) })
  expect(slider().value).toBe('1')
  press('Play')
  act(() => { vi.advanceTimersByTime(20500) })
  expect(slider().value).toBe('4')
  press('Play') // "Pause" would not be found: it stopped by itself
  expect(slider().value).toBe('0')
})

test('another situation starts from the beginning and stands still', async () => {
  const c: Simulation = {
    simulated_logic: '', findings: [], assumptions: [], not_simulated: [], scenarios: [s, { ...s, id: 'pump_blocked', title: 'Blocked', water_ml: 0 }],
    circuit: { status: 'not_run', tool: '', summary: '', help: '', checks: [], assumptions: [], not_modelled: [] },
    kicad: { files: [], status: 'not_checked', tool: '', summary: '', help: '', violations: [], limits: [] },
  }
  render(<SimulationView c={c} />)
  await screen.findByRole('slider')
  press('Next pump run')
  press('Play')
  fireEvent.change(screen.getByLabelText('Situation'), { target: { value: 'pump_blocked' } })
  expect(slider().value).toBe('0')
  screen.getByRole('button', { name: 'Play' })
  press('Next pump run')
  screen.getByText(/but no water moved/)
})
