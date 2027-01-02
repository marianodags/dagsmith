import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { ChatView, CodeView, InterfaceDiagram, SimulateView } from './VisualViews'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

test('interface diagram highlights the recorded connections', () => {
  const { container } = render(<InterfaceDiagram interfaces={[
    { net: 'SDA', kind: 'signal', volts: null, ends: ['U1 GPIO21', 'DS1 DATA'], firmware_pin: null },
    { net: 'GND', kind: 'ground', volts: null, ends: ['U1 GND', 'DS1 GND'], firmware_pin: null },
  ]} />)
  expect(container.querySelectorAll('svg path')).toHaveLength(4)
  fireEvent.change(screen.getByLabelText('Highlight interface'), { target: { value: 'SDA' } })
  expect(screen.getByText('SDA joins U1 GPIO21, DS1 DATA.')).toBeTruthy()
})

test('code view lists only source files in this project', async () => {
  const fetch = vi.fn(async () => Response.json([
    { path: 'src/main.cpp', bytes: 30 }, { path: 'notes.md', bytes: 20 }, { path: 'case.scad', bytes: 20 },
  ]))
  vi.stubGlobal('fetch', fetch)
  render(<CodeView project="p1" />)
  expect(await screen.findByRole('button', { name: /main.cpp/ })).toBeTruthy()
  expect(screen.queryByRole('button', { name: /notes.md|case.scad/ })).toBeNull()
  expect(fetch).toHaveBeenCalledWith('/api/projects/p1/files', expect.anything())
})

test('chat opens with the selected project', () => {
  render(<ChatView project="p1" />)
  expect(screen.getByRole('link', { name: 'Open project chat' }).getAttribute('href')).toBe('#/assistant/p1')
})

test('simulation view lists only the selected project runs', async () => {
  const fetch = vi.fn(async () => Response.json([{
    id: 'r1', name: 'Studio LED v1', status: 'refused', simulator: 'ngspice', at: '2026-12-30T12:00:00Z',
  }]))
  vi.stubGlobal('fetch', fetch)
  render(<SimulateView project="p1" artifacts={[]} />)
  expect(await screen.findByRole('link', { name: 'Studio LED v1' })).toHaveProperty('hash', '#/electronics/results/r1')
  expect(fetch).toHaveBeenCalledWith('/api/electronics/runs?project_id=p1&limit=50', expect.anything())
  expect(screen.getByText('Refused')).toBeTruthy()
})
