import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import examples from '../../../../backend/dagsmith/spice_examples.py?raw'
import { ExamplePhotos, photoOf } from './Photo'
import sources from './photos/SOURCES.md?raw'
import { Inspector } from './Schematic'

afterEach(cleanup)

test('a photo fits the kind of part, and an unknown part gets none', () => {
  expect([photoOf('R1', '10k'), photoOf('L1', '1m'), photoOf('M1', ''), photoOf('C1', '100n'), photoOf('C1', '1u'), photoOf('C1', '100u'), photoOf('D1', '', 'DX', '.model DX D(IS=1)')])
    .toEqual(['resistor', 'coil', 'mosfet', 'ceramic', 'ceramic', 'electrolytic', 'diode'])
  expect([photoOf('D1', '', 'DZ', '.model DZ D(BV=5.1)'), photoOf('D1', '', 'RED')]).toEqual(['zener', 'led'])
  expect([photoOf('Q1', ''), photoOf('V1', '5'), photoOf('X1', ''), photoOf('C1', '3000'), photoOf('C1', '{c}'), photoOf('', '')]).toEqual(Array(6).fill(undefined)) // no photo is better than a wrong one
})

test('every example circuit has photos, and every photo has a source', () => {
  const ids = [...examples.matchAll(/\{"id": "([^"]+)"/g)].map((m) => m[1])
  expect(ids.length).toBeGreaterThan(15)
  for (const id of ids) {
    const images = [...render(<ExamplePhotos id={id} />).container.querySelectorAll('img')]
    expect(images.length, id).toBeGreaterThan(0)
    expect(images.every((i) => i.getAttribute('src')?.includes('.jpg')), id).toBe(true)
    cleanup()
  }
  const files = Object.keys(import.meta.glob('./photos/*.jpg'))
  expect(files).toHaveLength(13)
  for (const f of files) expect(sources).toContain(`| ${f.split('/').at(-1)} |`)
})

test('the chosen part shows its photo beside its symbol and says that it is an example', () => {
  const part = { ref: 'R1', kind: 'resistor', value: '10k', model: '', pins: { 1: 'a', 2: '0' }, line: 2 }
  render(<Inspector netlist={'T\nR1 a 0 10k'} parsed={{ title: 'T', ground: '0', nets: [], components: [part] } as never} pick={{ part: 'R1' }} onPick={() => {}} />)
  expect(screen.getByRole('img', { name: 'Resistors' })).toBeTruthy()
  expect(screen.getByRole('img', { name: 'Its symbol' })).toBeTruthy()
  expect(screen.getByText(/An example, not your exact part/)).toBeTruthy()
})
