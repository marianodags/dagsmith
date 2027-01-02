import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Prose } from '../components/Prose'
import { toWav } from '../components/voice'
import { forgetTalk, Talk } from './Talk'

const said = (id: number, text: string, more = {}) => ({ id, at: '2026-01-01T00:00:00Z', who: 'dagsmith', spoken: false, text, source: 'fixed rules, no AI model', link: '', proposal: null, ...more })
const allReady = { ready: true, help: '', max_seconds: 60, speaks: true, speaker: 'am_liam' }
let status = allReady
let thread: unknown[] = []
let known: { id: string; title: string; updated_at: string }[] = []
let heard = 'plan the watter'
const sound = async () => new Response('mp3', { headers: { 'Content-Type': 'audio/mpeg' } })
let speak: () => Promise<Response> = sound
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => url === '/api/voice/speak' ? speak() : Response.json(
  url === '/api/voice/status' ? status : url === '/api/voice/transcribe' ? { text: heard }
    : init?.method === 'POST' ? { conversation_id: 'c1', reply: thread.at(-1) } : url.endsWith('/messages') ? thread
      : url === '/api/projects' ? [{ id: 'p1', name: 'Waterer' }] : url === '/api/assistant/conversations' ? known : []))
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
const play = vi.fn(async () => {}), pause = vi.fn()
class Sound { src = ''; onended?: () => void; play = play; pause = pause }

beforeEach(() => {
  forgetTalk(); known = []
  status = allReady; speak = sound; thread = [said(1, 'All good.')]; heard = 'plan the watter'
  vi.clearAllMocks()
  HTMLElement.prototype.setPointerCapture = vi.fn() // jsdom knows no active pointer
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('MediaRecorder', Recorder)
  vi.stubGlobal('OfflineAudioContext', Offline)
  vi.stubGlobal('Audio', Sound)
  URL.createObjectURL = vi.fn(() => 'blob:answer')
  URL.revokeObjectURL = vi.fn()
  Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia }, configurable: true })
})
afterEach(cleanup)

const talkButton = async () => {
  const b = await screen.findByRole('button', { name: 'Hold to talk' }) as HTMLButtonElement
  await vi.waitFor(() => expect(b.disabled).toBe(false))
  return b
}
const box = () => screen.getByLabelText('Your message') as HTMLTextAreaElement

test('project engineering starters fill the draft without sending', async () => {
  render(<Talk projectId="p1" />)
  const button = await screen.findByRole('button', { name: 'What requirements are missing for Waterer?' })
  fireEvent.click(button)
  expect(box().value).toBe('What requirements are missing for Waterer?')
  expect(posts('/api/assistant')).toEqual([])
})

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
  status = { ...allReady, ready: false, help: 'pip install faster-whisper' }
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

const send = (text: string) => { fireEvent.change(box(), { target: { value: text } }); fireEvent.click(screen.getByRole('button', { name: 'Send' })) }

test('answers are read by KokoroTTS, and talk or stop ends the sound', async () => {
  render(<Talk />)
  const b = await talkButton()
  fireEvent.click(screen.getByLabelText('Read answers aloud'))
  send('status')
  expect(await screen.findByText('Speaking')).toBeTruthy()
  expect(JSON.parse(posts('/api/voice/speak')[0] as string)).toEqual({ text: 'All good.' })
  await vi.waitFor(() => expect(b.disabled).toBe(false))
  await act(async () => { fireEvent.pointerDown(b, { button: 0 }) })
  expect(pause).toHaveBeenCalled()
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:answer')
  expect(screen.queryByRole('button', { name: 'Stop speaking' })).toBeNull()
  await act(async () => { fireEvent.pointerUp(b) })
  pause.mockClear()
  fireEvent.click(screen.getByRole('button', { name: 'Read aloud' }))
  await screen.findByText('Speaking')
  fireEvent.click(screen.getByRole('button', { name: 'Stop work' }))
  expect(pause).toHaveBeenCalled()
  await vi.waitFor(() => expect(JSON.parse(posts('/api/assistant').at(-1) as string).text).toBe('stop'))
})

test('a sound that arrives after Stop speaking or after leaving is not played', async () => {
  let arrive = (_: Response) => {}
  speak = () => new Promise((done) => { arrive = done })
  const page = render(<Talk />)
  await talkButton()
  send('status')
  const read = await screen.findByRole('button', { name: 'Read aloud' })
  fireEvent.click(read)
  expect(screen.getByText('Preparing voice')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Stop speaking' }))
  await act(async () => arrive(await sound()))
  fireEvent.click(read)
  page.unmount()
  await act(async () => arrive(await sound()))
  expect(posts('/api/voice/speak')).toHaveLength(2)
  expect(play).not.toHaveBeenCalled()
})

test('when KokoroTTS is not running the page says so and reads nothing by itself', async () => {
  status = { ...allReady, speaks: false }
  speak = async () => Response.json({ detail: 'KokoroTTS is not running at http://127.0.0.1:7860' }, { status: 409 })
  render(<Talk />)
  expect(await screen.findByText('KokoroTTS is not running')).toBeTruthy()
  expect((screen.getByLabelText('Read answers aloud') as HTMLInputElement).disabled).toBe(true)
  send('status')
  fireEvent.click(await screen.findByRole('button', { name: 'Read aloud' }))
  expect((await screen.findByRole('alert')).textContent).toContain('not running at http://127.0.0.1:7860')
  expect(posts('/api/voice/speak')).toHaveLength(1)
})

test('Enter sends, but not with Shift or while an input method is composing. Ask again only fills the box', async () => {
  thread = [said(1, 'plan it', { who: 'you', source: '' }), said(2, 'All good.')]
  render(<Talk />)
  await talkButton()
  fireEvent.click(screen.getByRole('button', { name: 'What waits for my decision?' }))
  expect(box().value).toBe('What waits for my decision?')
  fireEvent.keyDown(box(), { key: 'Enter', shiftKey: true })
  fireEvent.keyDown(box(), { key: 'Enter', isComposing: true })
  expect(posts('/api/assistant')).toEqual([])
  fireEvent.keyDown(box(), { key: 'Enter' })
  const again = await screen.findByRole('button', { name: 'Ask again' }) as HTMLButtonElement
  await vi.waitFor(() => expect(again.disabled).toBe(false))
  fireEvent.click(again)
  expect(box().value).toBe('plan it')
  expect(posts('/api/assistant')).toHaveLength(1)
})

test('Prose shows small Markdown, keeps plain text and never makes HTML or unsafe links', () => {
  const { container } = render(<Prose text={'# Result\nLine one\nLine two, 2**3 and __init__\n\n3. first\n7. **bold** `x`\n\n```cpp\nint a;\n```\n<img src=x onerror=alert(1)> [safe](https://evil.example/a) [bad](javascript:alert(1)) https://exämple.com'} />)
  expect(container.querySelector('p')?.textContent).toBe('Result')
  expect(screen.getByText(/Line one/).textContent).toBe('Line one\nLine two, 2**3 and __init__')
  expect([...container.querySelectorAll('li')].map((x) => [x.value, x.textContent])).toEqual([[3, 'first'], [7, 'bold x']])
  expect([container.querySelector('pre')?.textContent, screen.getByText('cpp') && 'cpp']).toEqual(['int a;', 'cpp'])
  expect(container.querySelector('img')).toBeNull()
  expect([...container.querySelectorAll('a')].map((a) => [a.getAttribute('href'), a.textContent])).toEqual([['https://evil.example/a', 'https://evil.example/a']])
  expect(container.textContent).toContain('[bad](javascript:alert(1)) https://exämple.com')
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

test('the chat, the project and the draft survive a visit to another page, and are not written to the browser store', async () => {
  const page = render(<Talk />)
  await talkButton()
  fireEvent.change(screen.getByLabelText('Project'), { target: { value: 'p1' } })
  send('status')
  await screen.findByText('All good.')
  await vi.waitFor(() => expect(box().readOnly).toBe(false))
  fireEvent.change(box(), { target: { value: 'half a thou' } })
  page.unmount()
  render(<Talk />)
  expect(screen.getByText('All good.')).toBeTruthy()
  expect(box().value).toBe('half a thou')
  await vi.waitFor(() => expect((screen.getByLabelText('Project') as HTMLSelectElement).value).toBe('p1'))
  expect(JSON.stringify({ ...localStorage })).not.toContain('half a thou')
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  await vi.waitFor(() => expect(JSON.parse(posts('/api/assistant').at(-1) as string)).toMatchObject({ conversation_id: 'c1', project_id: 'p1' }))
})

test('an answer that arrives while you are on another page is there when you come back, and is not asked twice', async () => {
  let arrive = (_: Response) => {}
  const plain = fetchMock.getMockImplementation()!
  fetchMock.mockImplementation((url, init) => url === '/api/assistant' ? new Promise<Response>((done) => { arrive = done }) : plain(url, init))
  const page = render(<Talk />)
  await talkButton()
  send('status')
  page.unmount()
  render(<Talk />)
  expect((screen.getByRole('button', { name: 'Send' }) as HTMLButtonElement).disabled).toBe(true)
  await act(async () => arrive(Response.json({ conversation_id: 'c1', reply: thread[0] })))
  expect(await screen.findByText('All good.')).toBeTruthy()
  expect(box().value).toBe('')
  expect(posts('/api/assistant')).toHaveLength(1)
  fetchMock.mockImplementation(plain)
})

test('Stop work without an open chat uses the chat of earlier stops and opens none', async () => {
  known = [{ id: 'other', title: 'Pump', updated_at: '2026-01-01T00:00:00Z' }, { id: 's1', title: 'stop', updated_at: '2026-01-01T00:00:00Z' }]
  thread = [said(1, 'Nothing is running.')]
  render(<Talk />)
  await talkButton()
  await screen.findByText('Conversations', { selector: 'button' })
  await vi.waitFor(() => expect(fetchMock.mock.calls.some(([u]) => u === '/api/assistant/conversations')).toBe(true))
  await act(async () => {})
  fireEvent.click(screen.getByRole('button', { name: 'Stop work' }))
  expect(await screen.findByText('Nothing is running.')).toBeTruthy()
  expect(JSON.parse(posts('/api/assistant')[0] as string)).toEqual({ text: 'stop', spoken: false, project_id: null, conversation_id: 's1' })
  expect(screen.getByText('Put a question in the message box')).toBeTruthy()
})

test('Stop work during the first answer goes into that same chat', async () => {
  known = [{ id: 'other', title: 'Pump', updated_at: '2026-01-01T00:00:00Z' }]
  const plain = fetchMock.getMockImplementation()!
  fetchMock.mockImplementation((url, init) => url === '/api/assistant' && !String(init?.body).includes('"stop"') ? new Promise<Response>(() => {}) : plain(url, init))
  render(<Talk />)
  await talkButton()
  send('plan it')
  known = [{ id: 'new', title: 'plan it', updated_at: '2026-01-02T00:00:00Z' }, ...known]
  fireEvent.click(screen.getByRole('button', { name: 'Stop work' }))
  await vi.waitFor(() => expect(JSON.parse(posts('/api/assistant').at(-1) as string)).toMatchObject({ text: 'stop', conversation_id: 'new' }))
  fetchMock.mockImplementation(plain)
})
