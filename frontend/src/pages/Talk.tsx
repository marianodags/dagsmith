import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { call, TOKEN, useLoad, type Project } from '../api'
import { Panel, Problem, useAction, when } from '../ui'

type Conversation = { id: string; title: string; updated_at: string }
type Message = {
  id: number; at: string; who: 'you' | 'dagsmith'; spoken: boolean; text: string; source: string; link: string
  proposal: 'open' | 'closed' | null
}
type Answer = { conversation_id: string; reply: Message }
type VoiceStatus = { ready: boolean; help: string; max_seconds: number }
type Transcript = { text: string }

const RATE = 16_000

/** 16 bit mono WAV, the only format the speech program accepts. */
export function toWav(samples: Float32Array): ArrayBuffer {
  const v = new DataView(new ArrayBuffer(44 + samples.length * 2))
  const text = (at: number, s: string) => [...s].forEach((c, i) => v.setUint8(at + i, c.charCodeAt(0)))
  text(0, 'RIFF'); v.setUint32(4, 36 + samples.length * 2, true); text(8, 'WAVEfmt '); v.setUint32(16, 16, true)
  v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, RATE, true); v.setUint32(28, RATE * 2, true)
  v.setUint16(32, 2, true); v.setUint16(34, 16, true); text(36, 'data'); v.setUint32(40, samples.length * 2, true)
  samples.forEach((s, i) => v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 32767, true))
  return v.buffer as ArrayBuffer
}

async function transcribe(recording: Blob, maxSeconds: number): Promise<string> {
  // Decoding in a 16 kHz context also converts the recording to 16 kHz.
  const audio = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(await recording.arrayBuffer())
  const mono = new Float32Array(Math.min(audio.length, maxSeconds * RATE))
  for (let c = 0; c < audio.numberOfChannels; c++) {
    const channel = audio.getChannelData(c)
    for (let i = 0; i < mono.length; i++) mono[i] += channel[i] / audio.numberOfChannels
  }
  const r = await fetch('/api/voice/transcribe', {
    method: 'POST', body: toWav(mono),
    headers: { Authorization: `Bearer ${localStorage.getItem(TOKEN) ?? ''}`, 'Content-Type': 'audio/wav' },
  })
  const data = await r.json().catch(() => undefined)
  if (!r.ok) throw new Error(data?.detail ?? `Dagsmith answered with error ${r.status}`)
  return (data as Transcript).text
}

/** Hold to record. `heard` gets the text; nothing is sent to Dagsmith by itself. */
function useRecorder(maxSeconds: number, heard: (text: string) => void) {
  const [state, setState] = useState<'idle' | 'recording' | 'writing'>('idle')
  const [error, setError] = useState<string>()
  const held = useRef(false)
  const recorder = useRef<MediaRecorder>(undefined)

  const release = useCallback(() => {
    held.current = false
    if (recorder.current?.state === 'recording') recorder.current.stop()
  }, [])

  const press = async () => {
    if (held.current || state !== 'idle') return
    held.current = true
    setError(undefined)
    setState('recording')
    let stream: MediaStream | undefined
    let limit: ReturnType<typeof setTimeout> | undefined
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } })
      if (!held.current) return // let go before the microphone was ready
      const rec = recorder.current = new MediaRecorder(stream)
      const parts: Blob[] = []
      const stopped = new Promise<void>((done, fail) => {
        rec.ondataavailable = (e) => parts.push(e.data)
        rec.onstop = () => done()
        rec.onerror = () => fail(new Error('The recording failed. Try again.'))
      })
      rec.start()
      limit = setTimeout(release, maxSeconds * 1000)
      await stopped
      stream.getTracks().forEach((t) => t.stop()) // the microphone is off before anything else happens
      setState('writing')
      const text = await transcribe(new Blob(parts, { type: rec.mimeType }), maxSeconds)
      if (text) heard(text)
      else setError('No speech was heard. Hold the button while you speak.')
    } catch (e) {
      const name = (e as Error).name
      setError(name === 'NotAllowedError' ? 'The browser may not use the microphone. Allow it in the address bar, then try again.'
        : name === 'NotFoundError' ? 'No microphone was found.' : name === 'EncodingError' ? 'The recording was too short. Hold the button while you speak.' : (e as Error).message)
    } finally {
      clearTimeout(limit)
      stream?.getTracks().forEach((t) => t.stop())
      held.current = false
      setState('idle')
    }
  }
  useEffect(() => release, [release])
  return { state, error, press, release, held }
}

/** Only voices that run on this computer. A voice from the internet would send the answer to a company. */
function useSpeech() {
  const synth = window.speechSynthesis as SpeechSynthesis | undefined
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([])
  const [speaking, setSpeaking] = useState<SpeechSynthesisUtterance>()
  useEffect(() => {
    if (!synth) return
    const update = () => setVoices(synth.getVoices().filter((v) => v.localService))
    update()
    synth.addEventListener('voiceschanged', update)
    return () => { synth.removeEventListener('voiceschanged', update); synth.cancel() }
  }, [synth])
  const cancel = () => { synth?.cancel(); setSpeaking(undefined) }
  const speak = (text: string) => {
    const voice = voices.find((v) => v.lang.startsWith('en')) ?? voices[0]
    if (!synth || !voice) return
    synth.cancel()
    const u = new SpeechSynthesisUtterance(text)
    u.voice = voice
    u.lang = voice.lang
    u.onend = u.onerror = () => setSpeaking((now) => (now === u ? undefined : now))
    setSpeaking(u)
    synth.speak(u)
  }
  return { ready: voices.length > 0, speaking: !!speaking, speak, cancel }
}

export function Talk() {
  const chats = useLoad<Conversation[]>('/assistant/conversations')
  const projects = useLoad<Project[]>('/projects')
  const voice = useLoad<VoiceStatus>('/voice/status')
  const [chat, setChat] = useState<string>()
  const [messages, setMessages] = useState<Message[]>([])
  const [project, setProject] = useState('')
  const [text, setText] = useState('')
  const [spoken, setSpoken] = useState(false)
  const [aloud, setAloud] = useState(false)
  const sending = useAction()
  const stopping = useAction()
  const speech = useSpeech()
  const max = voice.data?.max_seconds ?? 60
  const mic = useRecorder(max, (said) => { setText((t) => [t.trim(), said].filter(Boolean).join(' ')); setSpoken(true) })

  const open = async (id: string) => {
    setMessages(await call<Message[]>(`/assistant/conversations/${id}/messages`))
    setChat(id)
  }
  const show = async (a: Answer) => {
    if (aloud && !mic.held.current) speech.speak(a.reply.text)
    await Promise.all([open(a.conversation_id), chats.reload(), projects.reload()])
  }
  const post = (body: { text: string; spoken: boolean }) =>
    call<Answer>('/assistant', 'POST', { ...body, project_id: project || null, conversation_id: chat ?? null })
  const send = (e: FormEvent) => {
    e.preventDefault()
    speech.cancel()
    void sending.run(async () => {
      const answer = await post({ text, spoken })
      setText('')
      setSpoken(false)
      await show(answer)
    })
  }
  const stop = () => {
    speech.cancel()
    void stopping.run(async () => show(await post({ text: 'stop', spoken: false })))
  }
  const talk = () => { speech.cancel(); void mic.press() }
  const key = (e: KeyboardEvent, act: () => void) => {
    if (e.key !== ' ' && e.key !== 'Enter') return
    e.preventDefault()
    if (!e.repeat) act()
  }

  const canRecord = !!navigator.mediaDevices?.getUserMedia && 'MediaRecorder' in window && 'OfflineAudioContext' in window
  const why = voice.error ?? (!voice.data ? 'Checking if speech to text is ready…' : !voice.data.ready ? `Talking is not ready. ${voice.data.help}`
    : !canRecord ? 'This browser cannot record. Use Chrome, Edge or Firefox.' : '')

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Talk</h1>
      <div className="grid items-start gap-6 lg:grid-cols-[14rem_minmax(0,1fr)]">
        <Panel title="Conversations" action={<button className="btn" disabled={sending.busy} onClick={() => { setChat(undefined); setMessages([]) }}>New</button>}>
          <Problem>{chats.error}</Problem>
          {chats.data?.length === 0 && <p className="text-dim">None yet.</p>}
          <ul className="space-y-1">
            {chats.data?.map((c) => (
              <li key={c.id}><button className="w-full rounded px-2 py-1.5 text-left hover:text-accent aria-[current]:bg-raised" aria-current={c.id === chat || undefined}
                disabled={sending.busy} onClick={() => void sending.run(() => open(c.id))}><span className="block truncate">{c.title}</span><span className="block text-dim">{when(c.updated_at)}</span></button></li>
            ))}
          </ul>
        </Panel>
        <Panel title="Ask Dagsmith" action={<div className="flex gap-2">
          {speech.speaking && <button className="btn" onClick={speech.cancel}>Stop speaking</button>}
          <button className="btn" disabled={stopping.busy} onClick={stop}>Stop work</button></div>}>
          <div className="space-y-4">
            {messages.length === 0 && <p className="text-dim">Ask how a project is doing, what waits for you, or to create or plan a project. Approvals always need your click in the project page.</p>}
            <ul className="space-y-3" aria-live="polite">
              {messages.map((m) => (
                <li key={m.id} className={`rounded border border-line p-3 ${m.who === 'you' ? 'bg-raised' : ''}`}>
                  <p className="font-medium">{m.who === 'you' ? (m.spoken ? 'You, spoken' : 'You') : 'Dagsmith'}</p>
                  <p className="whitespace-pre-wrap break-words">{m.text}</p>
                  {m.proposal === 'open' && <button className="btn-main mt-2" disabled={sending.busy}
                    onClick={() => void sending.run(async () => show(await call<Answer>(`/assistant/messages/${m.id}/confirm`, 'POST')))}>Confirm</button>}
                  {m.proposal === 'closed' && <p className="mt-1 text-dim">This proposal is closed.</p>}
                  {m.link && <a className="mt-1 block w-fit text-accent hover:underline" href={m.link}>{m.link.startsWith('#/settings') ? 'Open Settings' : m.link === '#/projects' ? 'Open projects' : 'Open the project'}</a>}
                  {m.source && <p className="mt-1 text-dim">{m.source.startsWith('fixed rules') ? 'From Dagsmith records and fixed rules' : `Written by ${m.source}. It can be wrong, check it.`}</p>}
                </li>
              ))}
            </ul>
            {sending.busy && <p role="status" className="text-dim">Working…</p>}
            <form onSubmit={send} className="space-y-3">
              <label className="block"><span className="mb-1 block font-medium">Project</span>
                <select value={project} onChange={(e) => setProject(e.target.value)}>
                  <option value="">No project chosen</option>
                  {projects.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select></label>
              <label className="block"><span className="mb-1 block font-medium">Your message</span>
                <textarea rows={3} maxLength={4000} value={text} readOnly={sending.busy} onChange={(e) => { setText(e.target.value); if (!e.target.value) setSpoken(false) }} /></label>
              {spoken && <p className="text-dim">This is what Dagsmith heard. Correct it if needed, then send it.</p>}
              <Problem>{sending.error ?? stopping.error ?? mic.error}</Problem>
              <div className="flex flex-wrap items-center gap-3">
                <button type="submit" className="btn-main" disabled={sending.busy || mic.state !== 'idle' || !text.trim()}>Send</button>
                <button type="button" className="btn touch-none select-none aria-pressed:border-bad aria-pressed:text-bad" aria-pressed={mic.state === 'recording'} aria-describedby="talk-help"
                  disabled={!!why || sending.busy}
                  onPointerDown={(e) => { if (e.button === 0) { e.currentTarget.setPointerCapture(e.pointerId); talk() } }}
                  onPointerUp={mic.release} onPointerCancel={mic.release} onBlur={mic.release} onContextMenu={(e) => e.preventDefault()}
                  onKeyDown={(e) => key(e, talk)} onKeyUp={(e) => key(e, mic.release)}
                  onClick={(e) => { if (e.detail === 0) (mic.state === 'recording' ? mic.release : talk)() /* a screen reader can only click, so a click switches */ }}>
                  {mic.state === 'recording' ? 'Listening, let go to stop' : mic.state === 'writing' ? 'Writing it down…' : 'Hold to talk'}</button>
                <label className="flex items-center gap-2"><input type="checkbox" className="!w-auto accent-accent" checked={aloud} disabled={!speech.ready}
                  onChange={(e) => { setAloud(e.target.checked); if (!e.target.checked) speech.cancel() }} />Read answers aloud</label>
              </div>
              <p id="talk-help" className="break-words text-dim">{why || `Hold the button, or Space or Enter on it, for up to ${max} seconds. The recording stays on this computer and is not kept.`}</p>
              {!speech.ready && <p className="text-dim">Reading aloud needs a voice installed on this computer. This browser offers none.</p>}
            </form>
          </div>
        </Panel>
      </div>
    </div>
  )
}
