import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Talk, toWav } from './Talk'

const said = (id: number, text: string, more = {}) => ({ id, at: '2026-01-01T00:00:00Z', who: 'dagsmith', spoken: false, text, source: 'fixed rules, no AI model', link: '', proposal: null, ...more })
let status = { ready: true, help: '', max_seconds: 60 }
let thread: unknown[] = []
let heard = 'plan the watter'
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => Response.json(
  url === '/api/voice/status' ? status : url === '/api/voice/transcribe' ? { text: heard }
    : init?.method === 'POST' ? { conversation_id: 'c1', reply: thread.at(-1) } : url.endsWith('/messages') ? thread
      : url === '/api/projects' ? [{ id: 'p1', name: 'Waterer' }] : []))
const posts = (url: string) => fetchMock.mock.calls.filter(([u, i]) => u === url && i?.method === 'POST').map(([, i]) => i!.body)

const track = { stop: vi.fn() }
const getUserMedia = vi.fn(async () => ({ getTracks: () => [track] }))
class Recorder {
  state = 'inactive'; mimeType = 'audio/webm'
  ondataavailable?: (e: { data: Blob }) => void; onstop?: () => void
  start() { this.state = 'recording' }
  stop() { this.state = 'inactive'; this.ondataavailable?.({ data: new Blob(['x']) }); this.onstop?.() }
}
class Offline {
  constructor(_: number, __: number, readonly rate: number) {}
  decodeAudioData = async () => ({ length: this.rate, numberOfChannels: 2, getChannelData: (c: number) => new Float32Array(this.rate).fill(c ? 0 : 1) })
}
const local = { name: 'David', lang: 'en-US', localService: true }
const remote = { name: 'Cloud', lang: 'en-US', localService: false }
let voices = [remote, local]
const synth = { getVoices: () => voices, addEventListener: vi.fn(), removeEventListener: vi.fn(), speak: vi.fn(), cancel: vi.fn() }

beforeEach(() => {
  status = { ready: true, help: '', max_seconds: 60 }; thread = [said(1, 'All good.')]; heard = 'plan the watter'; voices = [remote, local]
  vi.clearAllMocks()
  HTMLElement.prototype.setPointerCapture = vi.fn() // jsdom knows no active pointer
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('MediaRecorder', Recorder)
  vi.stubGlobal('OfflineAudioContext', Offline)
  vi.stubGlobal('speechSynthesis', synth)
  vi.stubGlobal('SpeechSynthesisUtterance', class { constructor(readonly text: string) {} })
  Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia }, configurable: true })
})
afterEach(cleanup)

const talkButton = async () => {
  const b = await screen.findByRole('button', { name: 'Hold to talk' }) as HTMLButtonElement
  await vi.waitFor(() => expect(b.disabled).toBe(false))
  return b
}
const box = () => screen.getByLabelText('Your message') as HTMLTextAreaElement

test('the WAV has the right header and clips loud samples', () => {
  const v = new DataView(toWav(new Float32Array([0, 1, -1, 5])))
  const text = (at: number) => String.fromCharCode(...[0, 1, 2, 3].map((i) => v.getUint8(at + i)))
  expect([text(0), text(8), text(12), text(36)]).toEqual(['RIFF', 'WAVE', 'fmt ', 'data'])
  expect([v.byteLength, v.getUint32(4, true), v.getUint16(22, true), v.getUint32(24, true), v.getUint16(34, true), v.getUint32(40, true)]).toEqual([52, 44, 1, 16000, 16, 8])
  expect([0, 1, 2, 3].map((i) => v.getInt16(44 + i * 2, true))).toEqual([0, 32767, -32767, 32767])
})

test.each([
  ['mouse or touch', (b: Element) => fireEvent.pointerDown(b, { button: 0 }), (b: Element) => fireEvent.pointerUp(b)],
  ['Space', (b: Element) => { fireEvent.keyDown(b, { key: ' ' }); fireEvent.keyDown(b, { key: ' ', repeat: true }) }, (b: Element) => fireEvent.keyUp(b, { key: ' ' })],
  ['Enter', (b: Element) => fireEvent.keyDown(b, { key: 'Enter' }), (b: Element) => fireEvent.keyUp(b, { key: 'Enter' })],
  ['screen reader click', (b: Element) => fireEvent.click(b), (b: Element) => fireEvent.click(b)],
])('hold to talk with %s, then correct the text and send it as spoken', async (_, down, up) => {
  render(<Talk />)
  const b = await talkButton()
  await act(async () => { down(b) })
  expect(b.getAttribute('aria-pressed')).toBe('true')
  await act(async () => { up(b) })
  await vi.waitFor(() => expect(box().value).toBe('plan the watter'))
  expect(getUserMedia).toHaveBeenCalledTimes(1)
  expect(track.stop).toHaveBeenCalled()
  expect((posts('/api/voice/transcribe')[0] as ArrayBuffer).byteLength).toBe(44 + 32000)
  expect(posts('/api/assistant')).toEqual([]) // nothing is sent before you say so
  fireEvent.change(box(), { target: { value: 'plan the waterer' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  expect(await screen.findByText('All good.')).toBeTruthy()
  expect(JSON.parse(posts('/api/assistant')[0] as string)).toEqual({ text: 'plan the waterer', spoken: true, project_id: null, conversation_id: null })
  expect(box().value).toBe('')
})

test('letting go before the microphone is ready records nothing', async () => {
  let ready = (_: unknown) => {}
  getUserMedia.mockImplementationOnce(() => new Promise((done) => { ready = done as typeof ready }))
  render(<Talk />)
  const b = await talkButton()
  fireEvent.pointerDown(b, { button: 0 })
  fireEvent.pointerUp(b)
  await act(async () => ready({ getTracks: () => [track] }))
  expect(track.stop).toHaveBeenCalled()
  expect(posts('/api/voice/transcribe')).toEqual([])
  await talkButton()
})

test('talk is off with the reason when speech to text is not ready, typing still works', async () => {
  status = { ready: false, help: 'pip install faster-whisper', max_seconds: 60 }
  render(<Talk />)
  expect(await screen.findByText(/pip install faster-whisper/)).toBeTruthy()
  expect((screen.getByRole('button', { name: 'Hold to talk' }) as HTMLButtonElement).disabled).toBe(true)
  fireEvent.change(box(), { target: { value: 'status' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  await vi.waitFor(() => expect(JSON.parse(posts('/api/assistant')[0] as string).spoken).toBe(false))
})

test('a refused microphone and silence are explained', async () => {
  getUserMedia.mockRejectedValueOnce(Object.assign(new Error('x'), { name: 'NotAllowedError' }))
  render(<Talk />)
  const b = await talkButton()
  await act(async () => { fireEvent.pointerDown(b, { button: 0 }) })
  expect((await screen.findByRole('alert')).textContent).toContain('may not use the microphone')
  heard = ''
  await act(async () => { fireEvent.pointerDown(b, { button: 0 }) })
  await act(async () => { fireEvent.pointerUp(b) })
  expect(await screen.findByText(/No speech was heard/)).toBeTruthy()
})

test('answers are read with a local voice only, and talk or stop cancels it', async () => {
  render(<Talk />)
  const b = await talkButton()
  fireEvent.click(screen.getByLabelText('Read answers aloud'))
  fireEvent.change(box(), { target: { value: 'status' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  await vi.waitFor(() => expect(synth.speak).toHaveBeenCalledTimes(1))
  expect(synth.speak.mock.calls[0][0]).toMatchObject({ text: 'All good.', voice: local })
  expect(await screen.findByRole('button', { name: 'Stop speaking' })).toBeTruthy()
  await vi.waitFor(() => expect(b.disabled).toBe(false))
  synth.cancel.mockClear()
  await act(async () => { fireEvent.pointerDown(b, { button: 0 }) })
  expect(synth.cancel).toHaveBeenCalled()
  expect(screen.queryByRole('button', { name: 'Stop speaking' })).toBeNull()
  await act(async () => { fireEvent.pointerUp(b) })
  synth.cancel.mockClear()
  fireEvent.click(screen.getByRole('button', { name: 'Stop work' }))
  expect(synth.cancel).toHaveBeenCalled()
  await vi.waitFor(() => expect(JSON.parse(posts('/api/assistant').at(-1) as string).text).toBe('stop'))
})

test('without a local voice nothing is read aloud', async () => {
  voices = [remote]
  render(<Talk />)
  expect(await screen.findByText(/needs a voice installed on this computer/)).toBeTruthy()
  expect((screen.getByLabelText('Read answers aloud') as HTMLInputElement).disabled).toBe(true)
})

test('a proposal is confirmed by a click that sends only its number', async () => {
  thread = [said(7, 'I heard: plan the project Waterer.', { proposal: 'open' })]
  render(<Talk />)
  await talkButton()
  fireEvent.change(box(), { target: { value: 'plan it' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  const confirm = await screen.findByRole('button', { name: 'Confirm' })
  await vi.waitFor(() => expect((confirm as HTMLButtonElement).disabled).toBe(false))
  thread = [said(7, 'I heard: plan the project Waterer.', { proposal: 'closed' }), said(8, 'I started planning Waterer.')]
  fireEvent.click(confirm)
  expect(await screen.findByText('I started planning Waterer.')).toBeTruthy()
  expect(posts('/api/assistant/messages/7/confirm')).toEqual([undefined])
  expect(screen.queryByRole('button', { name: 'Confirm' })).toBeNull()
})
