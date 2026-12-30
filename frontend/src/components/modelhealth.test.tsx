import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { ProviderHealth } from '../api'
import { countdown, ModelHealth } from './ModelHealth'

const use = { calls: 4, success: 0.75, tokens_in: 12_300, tokens_out: 900 }
const model = { name: '', context: 128_000, listed: true, rest_until: null, last_ok: null, last_fail: null, kind: '', error: '' }
const gateway = (): ProviderHealth => ({
  id: 'g', name: 'Gateway', kind: 'openai_compatible', base_url: 'http://127.0.0.1:1/v1', key_source: 'keychain', auto_pick: true, reachable: true, key_refused: false,
  listed: 200, usable: 198, resting: 2, checked_at: new Date().toISOString(), last_error: { at: new Date().toISOString(), model: 'old/one', kind: 'not_found', error: 'answered 404' },
  day: use, week: { calls: 0, success: null, tokens_in: 0, tokens_out: 0 },
  models: [
    { ...model, model: 'busy/one', status: 'resting', kind: 'rate_limited', rest_until: new Date(Date.now() + 90_000).toISOString(), last_fail: new Date().toISOString(), error: 'answered 429' },
    { ...model, model: 'good/one', status: 'ok', last_ok: new Date().toISOString() },
  ],
})
let answer: ProviderHealth[]
const fetchMock = vi.fn(async (url: string, _init?: RequestInit) => Response.json(url.endsWith('/refresh') ? { offered: 200 } : answer))
const sent = () => fetchMock.mock.calls.filter(([, i]) => i?.method !== 'GET').map(([u, i]) => [u, i?.method, i?.body && JSON.parse(i.body as string)])

beforeEach(() => { answer = [gateway()]; vi.stubGlobal('fetch', fetchMock); fetchMock.mockClear() })
afterEach(() => { cleanup(); vi.useRealTimers() })

test('shows counts, the success rate and why a model rests', async () => {
  render(<ModelHealth />)
  const card = within(await screen.findByRole('article', { name: 'Gateway' }))
  expect(card.getByText('198')).toBeTruthy()
  expect(card.getByText('75% of 4 calls answered')).toBeTruthy()
  expect(card.getByText('No calls')).toBeTruthy()
  expect(card.getByText(/Too many requests/)).toBeTruthy()
  expect(card.getByText(/^1:(30|29|28)$/)).toBeTruthy()
  expect(card.getByText(/no longer has this model/)).toBeTruthy()
  expect(card.queryByRole('button', { name: 'Retry good/one' })).toBeNull()
})

test('retry, refresh and the switch send the right requests', async () => {
  render(<ModelHealth />)
  const click = async (role: string, name: string, n: number) => { fireEvent.click(await screen.findByRole(role, { name })); await waitFor(() => { expect(sent()).toHaveLength(n); expect((screen.getByRole('switch') as HTMLInputElement).disabled).toBe(false) }) }
  await click('button', 'Retry busy/one', 1)
  await click('button', 'Refresh the models of Gateway', 2)
  await click('switch', 'Let Dagsmith pick another model when this one fails, for Gateway', 3)
  expect(sent()).toEqual([['/api/providers/g/models/retry', 'POST', { model: 'busy/one' }], ['/api/providers/g/refresh', 'POST', undefined], ['/api/providers/g', 'PATCH', { auto_pick: false }]])
})

test('a refused key and an unreached provider are said in words, and it looks again by itself', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  render(<ModelHealth />)
  await screen.findByRole('article', { name: 'Gateway' })
  answer = [{ ...gateway(), key_refused: true }, { ...gateway(), id: 'x', name: 'Far', reachable: false, models: [], last_error: null }]
  await act(() => vi.advanceTimersByTimeAsync(15_100))
  expect(await screen.findByText('Key refused')).toBeTruthy()
  expect(screen.getByText('Not reached')).toBeTruthy()
  expect(screen.getByText(/Save a new key/)).toBeTruthy()
})

test('the time left is easy to read', () => {
  const at = (s: number) => countdown(new Date(s * 1000).toISOString(), 0)
  expect([at(65), at(0), at(12_000), at(400 * 86_400)]).toEqual(['1:05', '0:00', '3 h 20 min', ''])
})
