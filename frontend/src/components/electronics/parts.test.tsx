import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Parts } from './Parts'

const part = { library: 'Amps', name: 'AMP/B', description: 'Dual <b>amp</b>', keywords: '', datasheet: 'https://example.com/a.pdf', footprint: '', pins: 2, has_simulation_model: false }
const detail = { ...part, extends: 'AMP', units: [1, 2], pin_list: [{ number: '1', name: '~{RST}', type: 'open_collector', unit: 1 }, { number: '2', name: '', type: 'passive', unit: 0 }] }
let answers: Record<string, Response | unknown>
beforeEach(() => {
  answers = { '/api/electronics/parts?q=amp&library=&limit=100': [part], '/api/electronics/parts/Amps/AMP%2FB': detail }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => { const a = answers[url]; return a instanceof Response ? a : Response.json(a ?? { detail: 'Not found' }, { status: a ? 200 : 404 }) }))
})
afterEach(cleanup)
const search = () => { render(<Parts />); fireEvent.change(screen.getByLabelText('Name or words'), { target: { value: ' amp ' } }); fireEvent.click(screen.getByRole('button', { name: 'Search' })) }

test('a part is searched and opened, and what KiCad does not say stays not given', async () => {
  search()
  fireEvent.click(await screen.findByRole('button', { name: 'AMP/B' }))
  const link = await screen.findByRole('link', { name: part.datasheet })
  expect([link.getAttribute('href'), link.getAttribute('rel')]).toEqual([part.datasheet, 'noreferrer'])
  expect(screen.getAllByText('Not given')).toHaveLength(2) // keywords and footprint
  expect(screen.getByText(/cannot be simulated as this part/)).toBeTruthy()
  expect(screen.getByText(/not a maker's datasheet/)).toBeTruthy()
  expect(screen.getByRole('rowheader', { name: '1' }).closest('tr')!.textContent).toBe('1~{RST}open collector1')
  expect(screen.getByRole('rowheader', { name: '2' }).closest('tr')!.textContent).toBe('2No namepassiveAll')
  expect(document.querySelector('b')).toBeNull() // text, never markup
})

test('a datasheet field that is no web address is no link', async () => {
  answers['/api/electronics/parts/Amps/AMP%2FB'] = { ...detail, datasheet: 'javascript:alert(1)', has_simulation_model: true }
  search()
  fireEvent.click(await screen.findByRole('button', { name: 'AMP/B' }))
  expect(await screen.findByText('javascript:alert(1)')).toBeTruthy()
  expect(screen.queryByRole('link')).toBeNull()
  expect(screen.getByText(/Dagsmith does not load it/)).toBeTruthy()
})

test('without KiCad it says what is missing', async () => {
  answers['/api/electronics/parts?q=amp&library=&limit=100'] = Response.json({ detail: 'KiCad is not installed' }, { status: 404 })
  search()
  expect((await screen.findByRole('alert')).textContent).toContain('KiCad is not installed')
})
