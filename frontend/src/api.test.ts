import { afterEach, expect, test, vi } from 'vitest'
import { takeToken, TOKEN } from './api'

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
  history.replaceState(null, '', '/')
})

test('a valid start-link token replaces the saved token', async () => {
  localStorage.setItem(TOKEN, 'old-good-token')
  location.hash = '#token=new-good-token'
  const fetchMock = vi.fn(async () => ({ ok: true }) as Response)
  vi.stubGlobal('fetch', fetchMock)

  await takeToken()

  expect(fetchMock).toHaveBeenCalledWith('/api/overview', expect.objectContaining({
    headers: { Authorization: 'Bearer new-good-token' },
    signal: expect.any(AbortSignal),
  }))
  expect(localStorage.getItem(TOKEN)).toBe('new-good-token')
  expect(location.hash).toBe('#/')
})

test('a refused start-link token does not replace the saved token', async () => {
  localStorage.setItem(TOKEN, 'old-good-token')
  location.hash = '#token=wrong-token'
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 401 }) as Response))

  await takeToken()

  expect(localStorage.getItem(TOKEN)).toBe('old-good-token')
  expect(location.hash).toBe('#/')
})

test('a network failure keeps the old token and leaves the link available to retry', async () => {
  localStorage.setItem(TOKEN, 'old-good-token')
  location.hash = '#token=possibly-good-token'
  vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('offline') }))

  await takeToken()

  expect(localStorage.getItem(TOKEN)).toBe('old-good-token')
  expect(location.hash).toBe('#token=possibly-good-token')
})

test('a temporary server error keeps the old token and the link available to retry', async () => {
  localStorage.setItem(TOKEN, 'old-good-token')
  location.hash = '#token=possibly-good-token'
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 503 }) as Response))

  await takeToken()

  expect(localStorage.getItem(TOKEN)).toBe('old-good-token')
  expect(location.hash).toBe('#token=possibly-good-token')
})
