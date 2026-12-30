import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, expect, test } from 'vitest'
import { arrange, CircuitHologram } from './CircuitHologram'

afterEach(cleanup)
const circuit = {
  components: [{ ref: 'PS1', name: 'Supply', kind: 'supply' }, { ref: 'U1', name: 'Board', kind: 'controller' }],
  wiring: [{ net: 'GND', joins: ['PS1 -', 'U1 GND'] }, { net: 'GATE', joins: ['U1 GPIO26', 'R1 1'] }],
}

function Shown() {
  const [picked, pick] = useState('')
  return <CircuitHologram circuit={circuit} picked={picked} pick={pick} />
}

test('without WebGL it says so, and the list still tells what is joined', () => {
  render(<Shown />) // jsdom has no WebGL
  expect(screen.getByText(/^3D is not available/)).toBeTruthy()
  const choose = (value: string) => fireEvent.change(screen.getByLabelText('Show in 3D'), { target: { value } })
  choose('part U1')
  expect(screen.getByRole('status').textContent).toBe('U1 is Board. Pin GND on net GND, Pin GPIO26 on net GATE.')
  choose('net GATE')
  expect(screen.getByRole('status').textContent).toBe('Net GATE connects U1 GPIO26, R1 1.')
})

test.each([1, 2, 14, 15, 16, 40])('%i parts stand apart, with the controller in the middle', (count) => {
  const components = Array.from({ length: count }, (_, i) => ({ ref: `X${i}`, name: 'Part', kind: i === count - 1 ? 'controller' : undefined }))
  const spots = arrange({ components, wiring: [] })
  expect(new Set(spots.map((s) => s.ref)).size).toBe(count)
  expect(spots.find((s) => s.x === 0 && s.z === 0)?.kind).toBe('controller')
  spots.forEach((a, i) => spots.slice(i + 1).forEach((b) => expect(Math.hypot(a.x - b.x, a.z - b.z)).toBeGreaterThan(3.3)))
})

test('a part that only the wiring names is kept, and old results without a kind work', () => {
  const spots = arrange({ components: [{ ref: 'U1', name: 'Board' }], wiring: circuit.wiring })
  expect(spots.map((s) => s.ref).sort()).toEqual(['PS1', 'R1', 'U1'])
  expect(spots[0].ref).toBe('U1')
})
