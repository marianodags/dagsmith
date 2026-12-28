import { useCallback, useEffect, useRef, useState } from 'react'
import { TOKEN } from '../api'

export type VoiceStatus = { ready: boolean; help: string; max_seconds: number; speaks: boolean; speaker: string }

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

/** `call` only sends and reads JSON, so sound goes this way. */
async function post(path: string, body: BodyInit, type: string): Promise<Response> {
  const r = await fetch(`/api${path}`, {
    method: 'POST', body, headers: { Authorization: `Bearer ${localStorage.getItem(TOKEN) ?? ''}`, 'Content-Type': type },
  }).catch(() => { throw new Error('Dagsmith is not running. Start it, then reload this page.') })
  if (r.ok) return r
  const detail = (await r.json().catch(() => undefined))?.detail
  throw new Error(typeof detail === 'string' ? detail : `Dagsmith answered with error ${r.status}`)
}

async function transcribe(recording: Blob, maxSeconds: number): Promise<string> {
  // Decoding in a 16 kHz context also converts the recording to 16 kHz.
  const audio = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(await recording.arrayBuffer())
  const mono = new Float32Array(Math.min(audio.length, maxSeconds * RATE))
  for (let c = 0; c < audio.numberOfChannels; c++) {
    const channel = audio.getChannelData(c)
    for (let i = 0; i < mono.length; i++) mono[i] += channel[i] / audio.numberOfChannels
  }
  const { text } = await (await post('/voice/transcribe', toWav(mono), 'audio/wav')).json() as { text: string }
  return text
}

/** Hold to record. `heard` gets the text; nothing is sent to Dagsmith by itself. */
export function useRecorder(maxSeconds: number, heard: (text: string) => void) {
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

const MAX_SPOKEN = 4000

/** Reads one text at a time with your own KokoroTTS. `cancel` stops the sound and drops one that is still being made. */
export function useSpeech() {
  const [state, setState] = useState<'idle' | 'preparing' | 'speaking'>('idle')
  const [error, setError] = useState<string>()
  const turn = useRef(0) // goes up with every stop, so whatever comes later for an older turn is dropped
  const player = useRef<HTMLAudioElement>(undefined)
  const url = useRef('')

  const quiet = useCallback(() => {
    player.current?.pause()
    if (url.current) URL.revokeObjectURL(url.current)
    url.current = ''
    return ++turn.current
  }, [])
  useEffect(() => () => void quiet(), [quiet])

  const cancel = () => { setState('idle'); setError(undefined); return quiet() }
  const speak = async (text: string) => {
    const mine = cancel()
    const end = () => { if (mine === turn.current) cancel() }
    setState('preparing')
    try {
      const plain = text.replace(/\*\*|`+|^#+ /gm, '')
      const sound = await (await post('/voice/speak', JSON.stringify({ text: plain.slice(0, MAX_SPOKEN) }), 'application/json')).blob()
      if (mine !== turn.current) return
      const audio = player.current ??= new Audio()
      audio.src = url.current = URL.createObjectURL(sound)
      await audio.play()
      if (mine !== turn.current) return
      audio.onended = audio.onerror = end
      setState('speaking')
      if (plain.length > MAX_SPOKEN) setError(`This answer is long. Only its first ${MAX_SPOKEN} characters are read.`)
    } catch (e) {
      if (mine !== turn.current) return
      cancel()
      setError((e as Error).name === 'NotAllowedError' ? 'The browser blocked the sound. Click Read aloud under the answer.' : (e as Error).message)
    }
  }
  return { state, error, speak, cancel, isNow: (t: number) => t === turn.current }
}
