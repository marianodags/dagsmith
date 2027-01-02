import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Studio } from './Studio'

afterEach(cleanup)

test('studio checks a board selection and saves a project version', async () => {
  const profile = { name: 'ESP32', volts: 3.3, default_led: '18', default_button: '19',
    pins: { '18': { output: true, pullup: true }, '19': { output: true, pullup: true } },
    source: 'https://example.com/board', tool_source: 'https://example.com/tool', limits: 'Digital only' }
  const preview = { spec: { board: 'esp32dev', led_pin: '18', button_pin: '19', resistor_ohms: 330 },
    passed: true, checks: [{ name: 'Distinct pins', passed: true }], estimated_ma: 4.55,
    findings: [{ id: 'F-BUILD-01', name: 'Firmware compilation', status: 'not_checked', severity: 'informational',
      component: 'src/main.cpp', evidence: 'No compiler was run.', reference: 'Studio validation scope',
      correction: 'Compile the exported project.', verification: 'unverified' }],
    wiring: [['Board', '18', 'Resistor', '1', 'LED output']], files: { 'src/main.cpp': 'void setup() {}' } }
  let saved = false
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/studio/profiles') return Response.json({ esp32dev: profile })
    if (url === '/api/projects?archived=false') return Response.json([{ id: 'p1', name: 'Demo' }])
    if (url === '/api/studio/preview') return Response.json(preview)
    if (url === '/api/studio/designs/d1/simulation') {
      const plan = { name: 'Studio LED v1', project_id: 'p1', netlist: 'LED model', analysis: { kind: 'op' },
        measures: [], assumptions: ['Fixed LED drop'] }
      return Response.json(init?.method === 'POST'
        ? { ...plan, id: 'r1', at: '2026-12-30T12:00:00Z', status: 'refused', detail: 'Simulator unavailable', simulator: 'ngspice', version: '' } : plan)
    }
    if (url === '/api/studio/projects/p1/designs') {
      const version = { id: 'd1', version: 1, snapshot: preview }
      if (init?.method === 'POST') { saved = true; return Response.json(version) }
      return Response.json(saved ? [version] : [])
    }
    return Response.json({}, { status: 404 })
  })
  vi.stubGlobal('fetch', fetch)
  render(<Studio />)
  fireEvent.change(await screen.findByLabelText('Project'), { target: { value: 'p1' } })
  fireEvent.click(await screen.findByRole('button', { name: 'Check design' }))
  expect(await screen.findByText('Digital checks passed')).toBeTruthy()
  expect(screen.getByText('not checked · Firmware compilation')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Save project version' }))
  expect(await screen.findByText('Version 1 · ESP32')).toBeTruthy()
  expect(fetch).toHaveBeenCalledWith('/api/studio/preview', expect.objectContaining({ method: 'POST' }))
  fireEvent.change(screen.getByLabelText('LED pin'), { target: { value: '19' } })
  expect(screen.queryByRole('button', { name: 'Save project version' })).toBeNull()
  fireEvent.click(screen.getByText('Version 1 · ESP32'))
  fireEvent.click(screen.getByRole('button', { name: 'Prepare DC simulation' }))
  expect(await screen.findByText('DC simulation plan')).toBeTruthy()
  expect(fetch.mock.calls.filter(([url, init]) => url === '/api/studio/designs/d1/simulation' && init?.method === 'POST')).toHaveLength(0)
  fireEvent.click(screen.getByRole('button', { name: 'Run DC simulation' }))
  expect(await screen.findByRole('link', { name: 'Open saved simulation' })).toHaveProperty('hash', '#/electronics/results/r1')
})

test('a source design link opens the matching project and version', async () => {
  const profile = { name: 'ESP32', volts: 3.3, default_led: '18', default_button: '19',
    pins: { '18': { output: true, pullup: true }, '19': { output: true, pullup: true } },
    source: 'https://example.com/board', tool_source: 'https://example.com/tool', limits: 'Digital only' }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url === '/api/studio/designs/d1/simulation') return Response.json({ project_id: 'p1' })
    if (url === '/api/studio/profiles') return Response.json({ esp32dev: profile })
    if (url === '/api/projects?archived=false') return Response.json([{ id: 'p1', name: 'Demo' }])
    if (url === '/api/studio/projects/p1/designs') return Response.json([{ id: 'd1', version: 1,
      snapshot: { spec: { board: 'esp32dev' }, passed: true, checks: [], estimated_ma: 4.55 } }])
    return Response.json({}, { status: 404 })
  }))
  render(<Studio designId="d1" />)
  expect(await screen.findByText('Version 1 · ESP32')).toBeTruthy()
  expect((screen.getByLabelText('Project') as HTMLSelectElement).value).toBe('p1')
  expect(screen.getByText('Version 1 · ESP32').closest('details')?.open).toBe(true)
})
