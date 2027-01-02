import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Board } from './Board'

vi.mock('../../work', () => ({ useWork: () => ({ projects: [{ id: 'p1', name: 'Waterer' }] }) }))

const line = { id: 'b1', project_id: 'p1', project: 'Waterer', circuit_version: 2, approved: false, created_at: '2026-12-30T10:00:00Z', status: 'rule_checked', routed: 11, nets: 11, version: 'KiCad 10.0.9', errors: 0 }
const good = {
  ...line, seconds: 40, not_covered: ['It was never built.'], files: [{ name: 'preview.png', bytes: 50, sha256: 'a' }, { name: 'gerbers.zip', bytes: 43000, sha256: 'b' }], drc: { errors: [], warnings: [], unconnected: 0 },
  board: { name: 'Carrier', width_mm: 97, height_mm: 60, notes: ['Measure the rows.'], nets: [{ name: '+5V', width_mm: 1.37, why: '3 A', joins: ['J1 1', 'J2 19'], routed: true }] },
}
const broken = { ...good, status: 'has_errors', routed: 0, files: [{ name: 'board.kicad_pcb', bytes: 9, sha256: 'c' }], drc: { errors: [{ severity: 'error', type: 'clearance', text: 'Too close', where: ['Pad 1 of R1'] }], warnings: [], unconnected: 1 } }

let boards: unknown[], one: unknown
beforeEach(() => {
  localStorage.setItem('dagsmith-token', 'secret')
  boards = []; one = good
  URL.createObjectURL = vi.fn(() => 'blob:x'); URL.revokeObjectURL = vi.fn()
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    if (init.method === 'POST') { boards = [line]; return Response.json(one, { status: 201 }) }
    if (url.endsWith('/boards')) return Response.json(boards)
    return url.includes('/files/') || url.endsWith('/preview') ? new Response('data') : Response.json(one)
  }))
})
afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear() })

test('makes a board, says what it is not, and downloads with the token', async () => {
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  render(<Board />)
  await screen.findByText('No board is made yet.')
  fireEvent.click(screen.getByRole('button', { name: 'Make the board' }))
  await screen.findByText('Not for ordering before a person checked it.')
  screen.getByText(/version 2\) was not approved/)
  screen.getByText(/11 of 11 nets are routed\. 0 errors/)
  for (const text of ['It was never built.', 'Measure the rows.', '1.37 mm', '3 A']) screen.getByText(text)
  expect((await screen.findByRole('img', { name: /Carrier from above/ })).getAttribute('src')).toBe('blob:x')
  fireEvent.click(screen.getByRole('button', { name: 'Download gerbers.zip' }))
  await waitFor(() => expect(click).toHaveBeenCalledOnce())
  const [, init] = vi.mocked(fetch).mock.calls.find(([u]) => u === '/api/electronics/boards/b1/files/gerbers.zip')!
  expect((init!.headers as Record<string, string>).Authorization).toBe('Bearer secret')
  click.mockRestore()
})

test('a broken board shows its errors and has no factory files', async () => {
  boards = [{ ...line, status: 'has_errors' }]; one = broken
  render(<Board />)
  await screen.findByText('Too close')
  screen.getByText(/no files for a factory/)
  screen.getByText('There is no picture of this board.')
  expect(screen.queryByRole('button', { name: /gerbers/ })).toBeNull()
})

test('the reference power supply can be made, and says that nobody approved it', async () => {
  one = { ...good, project_id: null, project: 'Programmable power supply (reference)', circuit_version: null }
  render(<Board />)
  fireEvent.change(await screen.findByLabelText('Circuit'), { target: { value: 'power-supply' } })
  fireEvent.click(screen.getByRole('button', { name: 'Make the board' }))
  await screen.findByText(/own reference design\. Nobody has approved/)
  expect(vi.mocked(fetch).mock.calls.some(([u, i]) => u === '/api/electronics/boards/power-supply' && i?.method === 'POST')).toBe(true)
})

test('project workspace shows only its own boards and fixes the project for new boards', async () => {
  boards = [{ ...line, project_id: 'p2', project: 'Other project' }, line]
  render(<Board projectId="p1" />)
  await screen.findByText('Project boards')
  expect(screen.queryByText('Other project')).toBeNull()
  expect((screen.getByLabelText('Circuit') as HTMLSelectElement).value).toBe('p1')
  expect(screen.queryByRole('option', { name: /reference/ })).toBeNull()
})
