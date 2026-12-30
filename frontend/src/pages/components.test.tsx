import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { PartOption, PartRecord, PartShortlist } from '../api'
import { Components } from './Components'

const part = (id: string, more: Partial<PartRecord> = {}): PartRecord => ({
  id, manufacturer: 'Maker', mpn: id.toUpperCase(), name: `The ${id}`, category: 'electronics', kind: 'fuse', kind_name: 'Fuse', datasheet_url: 'https://maker.example/a.pdf', product_url: null, availability: null, note: '',
  ratings: [{ name: 'rated_current', group: 'electrical', label: 'Rated current', value: 2, unit: 'A', quote: 'Rated 2 A', unit_quote: '', url: 'https://maker.example/a.pdf', page: 2, proven: true }],
  status: 'verified', named: true, checked_at: '2026-12-30T10:00:00Z', record_sha256: 'a'.repeat(64), in_design: false, needs_review: true, review: null, ...more,
})
const row = { check: 'Holds the current', kind: 'min' as const, need: 1, has: 2, unit: 'A', reserve: 1.25, room: 2, result: 'pass' as const, why: '' }
const option = (component_id: string, more: Partial<PartOption> = {}): PartOption => ({ component_id, verdict: 'fits', reason: 'All checks hold', missing: [], status: 'verified', room: 2, rows: [row], ...more })
const list: PartShortlist = {
  id: 'fuse', job: 'The only way in', kind: 'fuse', name: 'Fuse', needs_review: true, order: 'Plain order', in_design: [], needs: [{ name: 'load_a', value: 1, unit: 'A', why: 'Normal work' }, { name: 'width', value: null, unit: 'mm', why: 'Width of the belt' }],
  options: [option('f1', { verdict: 'missing_data', reason: 'Not known: voltage, DC', missing: ['Voltage, DC'], rows: [row, { ...row, check: 'Voltage, DC', has: null, room: null, result: 'unknown', why: 'No such number' }] }), option('f2', { verdict: 'rejected', reason: 'Too small' })],
}
let answers: Record<string, unknown>
beforeEach(() => {
  answers = { 'GET /components': [part('f1'), part('f2', { status: 'partly' }), part('m1', { kind: 'motor', kind_name: 'Gear motor', category: 'actuators', needs_review: false })], 'GET /components/shortlist': [list],
    'POST /components/f1/review': part('f1'), 'POST /components/f1/verify': part('f1') }
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => Response.json(answers[`${init.method ?? 'GET'} ${url.replace('/api', '')}`] ?? null)))
})
afterEach(() => { cleanup(); location.hash = ''; vi.unstubAllGlobals() })
const posts = () => vi.mocked(fetch).mock.calls.filter(([, i]) => i?.method === 'POST')

test('the shortlist gives a reason, shows missing numbers and keeps what does not fit apart', async () => {
  render(<Components />)
  const good = await screen.findByRole('list', { name: 'Parts that no check rules out' })
  expect(within(good).getByText('Maker F1')).toBeTruthy()
  expect(within(good).getByText('Numbers missing')).toBeTruthy()
  expect(within(good).getByText('Not known: voltage, DC.')).toBeTruthy()
  expect(within(good).getByText('Needs your review')).toBeTruthy()
  expect(within(good).queryByText('Maker F2')).toBeNull()
  expect(screen.getByText('Too small.')).toBeTruthy()
  expect(screen.getByText('Not decided')).toBeTruthy()
})

test('parts are filtered by category, words and status', async () => {
  render(<Components tab="parts" />)
  expect(await screen.findByText('F1')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: /Actuators/ }))
  expect(screen.queryByText('F1')).toBeNull()
  expect(screen.getByText('M1')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: /^All/ }))
  fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'partly' } })
  expect(screen.queryByText('M1')).toBeNull()
  fireEvent.change(screen.getByLabelText('Search parts'), { target: { value: 'rocket' } })
  expect(screen.getByText(/No part fits this search/)).toBeTruthy()
})

test('a number stands with its quote and its page, and stock is never guessed', async () => {
  render(<Components tab="parts" item="f1" />)
  expect(await screen.findByText('“Rated 2 A”')).toBeTruthy()
  expect(screen.getByRole('link', { name: /^Source, page 2/ }).getAttribute('href')).toBe('https://maker.example/a.pdf#page=2')
  expect(screen.getByText('Not checked')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: /Check again/ }))
  await waitFor(() => expect(posts().map(([u]) => u)).toEqual(['/api/components/f1/verify']))
})

test('a review needs a reason and is tied to the record you saw', async () => {
  render(<Components tab="parts" item="f1" />)
  fireEvent.click(await screen.findByRole('button', { name: 'Approve this part' }))
  expect(posts()).toHaveLength(0)
  fireEvent.change(screen.getByLabelText('Why'), { target: { value: 'I read the sheet' } })
  fireEvent.click(screen.getByRole('button', { name: 'Approve this part' }))
  await waitFor(() => expect(posts()).toHaveLength(1))
  expect(JSON.parse(posts()[0][1]!.body as string)).toEqual({ record_sha256: 'a'.repeat(64), approved: true, reason: 'I read the sheet' })
})

test('a part that is not fully checked cannot be approved, and an old review is shown as old', async () => {
  answers['GET /components'] = [part('f2', { status: 'partly', review: { approved: true, reason: 'Looked good', at: '2026-12-30T10:00:00Z', by: 'You, on this computer', current: false } })]
  render(<Components tab="parts" item="f2" />)
  expect((await screen.findByRole('button', { name: 'Approve this part' }) as HTMLButtonElement).disabled).toBe(true)
  expect((screen.getByRole('button', { name: 'Refuse this part' }) as HTMLButtonElement).disabled).toBe(false)
  expect(screen.getAllByText('Changed since your review').length).toBeGreaterThan(0)
  expect(screen.getByText(/no longer counts/)).toBeTruthy()
})
