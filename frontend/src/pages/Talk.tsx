import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent, type KeyboardEvent } from 'react'
import { call, useLoad, type Project } from '../api'
import { Icon } from '../components/Icon'
import { ProjectFacts } from '../components/ProjectFacts'
import { Copy, Prose } from '../components/Prose'
import { useRecorder, useSpeech, type VoiceStatus } from '../components/voice'
import { Badge, Loading, Panel, Problem, useAction, when } from '../ui'
import { useWork } from '../work'

type Conversation = { id: string; title: string; updated_at: string }
type Message = {
  id: number; at: string; who: 'you' | 'dagsmith'; spoken: boolean; text: string; source: string; link: string
  proposal: 'open' | 'closed' | null; expires_at: string | null
}
type Answer = { conversation_id: string; reply: Message }

/** The open chat and the draft live outside the page, so they survive a visit to another page. In memory only: a reload forgets them. */
type Kept = { chat?: string; messages: Message[]; project: string; text: string; spoken: boolean; busy: boolean }
const NOTHING: Kept = { chat: undefined, messages: [], project: '', text: '', spoken: false, busy: false }
let kept = NOTHING
const watchers = new Set<() => void>()
const keep = (part: Partial<Kept>) => { kept = { ...kept, ...part }; watchers.forEach((w) => w()) }
const watch = (w: () => void) => { watchers.add(w); return () => { watchers.delete(w) } }
export const forgetTalk = () => keep(NOTHING)

const isWide = () => window.innerWidth >= 1440 // the same width as min-[1440px] below

/** What the conversation does right now, as a picture. The words next to it say the same. */
function Orb({ mood }: { mood: 'ready' | 'listening' | 'thinking' | 'speaking' }) {
  const busy = mood !== 'ready', tint = mood === 'listening' ? 'text-bad' : busy ? 'text-ember' : 'text-accent'
  return (
    <div className={`flex flex-col items-center gap-2 py-3 transition-colors ${tint}`}>
      <svg aria-hidden viewBox="-100 -100 200 200" className="size-32 overflow-visible" fill="none" stroke="currentColor">
        <defs><radialGradient id="orb"><stop offset="0" stopColor="currentColor" stopOpacity=".95" /><stop offset=".35" stopColor="currentColor" stopOpacity=".35" /><stop offset="1" stopColor="currentColor" stopOpacity="0" /></radialGradient></defs>
        <circle r="96" fill="url(#orb)" stroke="none" className={busy ? 'animate-pulse-slow' : ''} opacity={busy ? 0.9 : 0.5} />
        {[[40, '170 40', 9], [56, '60 22 130 30', 14], [72, '3 6', 40], [86, '210 90', 22]].map(([radius, dash, seconds], i) => (
          <circle key={radius} r={radius} strokeWidth={i === 2 ? 5 : 1.5} strokeDasharray={dash} opacity={0.85 - i * 0.15} className="animate-spin" style={{ animationDuration: `${Number(seconds) / (busy ? 3 : 1)}s`, animationDirection: i % 2 ? 'reverse' : 'normal' }} />
        ))}
        <circle r="9" fill="currentColor" stroke="none" />
      </svg>
      <p className="font-display text-lg font-semibold">{{ ready: 'What shall we work on?', listening: 'I am listening', thinking: 'Thinking', speaking: 'Speaking' }[mood]}</p>
    </div>
  )
}

/** Starting questions. They only fill the message box. Those without a project end where its name goes. */
const starters = (project?: string) => [
  project ? `How is ${project} doing?` : 'How are all projects doing?',
  'Explore an engineering idea: ',
  'What waits for my decision?',
  `Explain the latest result of ${project ?? ''}`,
  ...(project ? [
    `What requirements are missing for ${project}?`,
    `What evidence supports the design of ${project}?`,
    `What should we test next for ${project}?`,
    `Draft a documentation outline for ${project}.`,
  ] : []),
  'Create a project called ',
  `Plan the project ${project ?? ''}`,
]

function Entry({ m, busy, canRead, onConfirm, onRead, onAgain }: {
  m: Message; busy: boolean; canRead: boolean; onConfirm: () => void; onRead: () => void; onAgain?: () => void
}) {
  const mine = m.who === 'you'
  const rules = m.source.startsWith('fixed rules')
  const byModel = !mine && !!m.source && !rules
  return (
    <li className={`grid gap-x-4 gap-y-2 border-l-2 px-3 py-3 sm:grid-cols-[8.5rem_minmax(0,1fr)] ${m.proposal === 'open' ? 'border-l-warn bg-warn/5' : mine ? 'border-l-line bg-raised/35' : byModel ? 'border-l-teal' : 'border-l-accent'}`}>
      <div className="space-y-1 text-xs">
        <p className="text-sm font-medium">{mine ? (m.spoken ? 'You, spoken' : 'You') : 'Dagsmith'}</p>
        {byModel && <p className="text-teal">Written by a model</p>}
        {m.proposal === 'open' && <Badge tone="warn" open>Proposal</Badge>}
        <time className="font-mono text-dim" dateTime={m.at}>{when(m.at)}</time>
      </div>
      <div className="min-w-0 space-y-2">
        {byModel ? <Prose text={m.text} /> : <p className="whitespace-pre-wrap break-words">{m.text}</p>}
        {m.proposal === 'open' && <div className="flex flex-wrap items-center gap-3"><button type="button" className="btn-main" disabled={busy} onClick={onConfirm}>Confirm</button>
          <span className="text-dim">Nothing starts before you click.{m.expires_at && ` It works until ${when(m.expires_at)}.`}</span></div>}
        {m.proposal === 'closed' && <p className="text-dim">This proposal is closed.</p>}
        {m.link && <a className="link block w-fit" href={m.link}>{m.link.startsWith('#/settings') ? 'Open Settings' : m.link === '#/projects' ? 'Open projects' : 'Open the project'}</a>}
        {m.source && <p className="break-words text-xs text-dim">{rules ? 'From Dagsmith records and fixed rules' : `Written by ${m.source}. It can be wrong, check it.`}</p>}
        <div className="-ml-2 flex flex-wrap gap-1">
          {!mine && <><Copy text={m.text} label="Copy answer" /><button type="button" className="btn-quiet text-xs" disabled={!canRead} onClick={onRead}><Icon name="speaker" />Read aloud</button></>}
          {onAgain && <button type="button" className="btn-quiet text-xs" disabled={busy} onClick={onAgain}>Ask again</button>}
        </div>
      </div>
    </li>
  )
}

export function Talk({ projectId }: { projectId?: string }) {
  const appliedProject = useRef<string>(undefined)
  const chats = useLoad<Conversation[]>('/assistant/conversations')
  const projects = useLoad<Project[]>('/projects')
  const voice = useLoad<VoiceStatus>('/voice/status')
  const work = useWork()
  const { chat, messages, text, spoken, busy, ...rest } = useSyncExternalStore(watch, () => kept)
  const project = projects.data && !projects.data.some((p) => p.id === rest.project) ? '' : rest.project // it can be gone by now
  useEffect(() => {
    if (!projectId) { appliedProject.current = undefined; return }
    if (!busy && appliedProject.current !== projectId && projects.data) {
      appliedProject.current = projectId
      const selected = projects.data.some((p) => p.id === projectId) ? projectId : ''
      keep({ project: selected, ...(rest.project !== selected ? { chat: undefined, messages: [] } : {}) })
    }
  }, [projectId, projects.data, busy, rest.project])
  const [stopped, setStopped] = useState('') // the answer to a stop without an open chat
  const [aloud, setAloud] = useState(false)
  const [side, setSide] = useState({ chats: isWide(), facts: isWide() })
  const log = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLTextAreaElement>(null)
  const sending = useAction()
  const stopping = useAction()
  const speech = useSpeech()
  const max = voice.data?.max_seconds ?? 60
  const mic = useRecorder(max, (said) => keep({ text: [kept.text.trim(), said].filter(Boolean).join(' '), spoken: true }))

  useEffect(() => { if (speech.error) void voice.reload() }, [speech.error, voice.reload]) // KokoroTTS may have stopped since the page opened
  useEffect(() => { if (log.current) log.current.scrollTop = log.current.scrollHeight }, [messages])
  useEffect(() => {
    let was = isWide()
    const look = () => { if (isWide() !== was) { was = !was; setSide({ chats: was, facts: was }) } }
    addEventListener('resize', look)
    return () => removeEventListener('resize', look)
  }, [])
  // On a small screen only one side part is open, so the message box stays in reach.
  const fold = (part: 'chats' | 'facts') => setSide((s) => ({ ...(isWide() ? s : { chats: false, facts: false }), [part]: !s[part] }))

  const open = async (id: string) => {
    keep({ messages: await call<Message[]>(`/assistant/conversations/${id}/messages`), chat: id })
  }
  /** One at a time, also when you leave the page and come back before the answer. */
  const act = (what: () => Promise<unknown>) => {
    if (kept.busy) return
    setStopped('')
    void sending.run(async () => { keep({ busy: true }); try { await what() } finally { keep({ busy: false }) } })
  }
  const show = async (a: Answer, turn: number) => {
    if (aloud && !mic.held.current && speech.isNow(turn)) void speech.speak(a.reply.text)
    await Promise.all([open(a.conversation_id), chats.reload(), projects.reload(), work.reload()])
  }
  const post = (body: { text: string; spoken: boolean }, to = chat) =>
    call<Answer>('/assistant', 'POST', { ...body, project_id: project || null, conversation_id: to ?? null })
  const canSend = !busy && mic.state === 'idle' && !!text.trim()
  const send = () => {
    if (!canSend) return
    const turn = speech.cancel()
    act(async () => {
      const answer = await post({ text, spoken })
      keep({ text: '', spoken: false })
      await show(answer, turn)
    })
  }
  const stop = () => {
    const turn = speech.cancel()
    void stopping.run(async () => {
      if (chat) return show(await post({ text: 'stop', spoken: false }), turn)
      // Every stop must be in some chat. Without an open one, use the chat whose first message is still being answered, else the one that earlier stops made.
      const list = busy ? await call<Conversation[]>('/assistant/conversations').catch(() => chats.data) : chats.data
      const fresh = busy ? list?.find((c) => !chats.data?.some((old) => old.id === c.id)) : undefined
      const { reply } = await post({ text: 'stop', spoken: false }, (fresh ?? list?.find((c) => c.title === 'stop'))?.id)
      setStopped(reply.text)
      if (aloud && !mic.held.current && speech.isNow(turn)) void speech.speak(reply.text)
      await Promise.all([chats.reload(), work.reload()])
    })
  }
  const confirm = (id: number) => {
    const turn = speech.cancel()
    act(async () => show(await call<Answer>(`/assistant/messages/${id}/confirm`, 'POST'), turn))
  }
  const fill = (words: string, wasSpoken = false) => { keep({ text: words, spoken: wasSpoken }); box.current?.focus() }
  const talk = () => { speech.cancel(); void mic.press() }
  const key = (e: KeyboardEvent, act: () => void) => {
    if (e.key !== ' ' && e.key !== 'Enter') return
    e.preventDefault()
    if (!e.repeat) act()
  }
  const enter = (e: KeyboardEvent) => {
    if (e.key !== 'Enter' || e.shiftKey || e.nativeEvent.isComposing || e.keyCode === 229 /* Safari ends composing before this key */) return
    e.preventDefault()
    if (!e.repeat) send()
  }

  const canRecord = !!navigator.mediaDevices?.getUserMedia && 'MediaRecorder' in window && 'OfflineAudioContext' in window
  const why = voice.error ?? (!voice.data ? 'Checking if speech to text is ready…' : !voice.data.ready ? `Talking is not set up. ${voice.data.help}`
    : !canRecord ? 'This browser cannot record. Use Chrome, Edge or Firefox.' : '')
  const name = projects.data?.find((p) => p.id === project)?.name
  const lastMine = messages.findLast((m) => m.who === 'you')?.id
  const speaks = !!voice.data?.speaks

  return (
    // The height is the window without the top bar, the padding and, on a small screen, the menu bar.
    <div className="flex h-[calc(100dvh-8.5rem)] min-h-[30rem] flex-col gap-3 lg:h-[calc(100dvh-6rem)]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div><h1>AI Copilot</h1><p className="text-xs text-dim">Project-aware engineering assistance</p></div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-quiet min-h-9" aria-expanded={side.chats} onClick={() => fold('chats')}>Conversations</button>
          <button type="button" className="btn-quiet min-h-9" aria-expanded={side.facts} onClick={() => fold('facts')}>Project facts</button>
        </div>
      </div>
      <div className="flex min-h-0 flex-1 flex-col gap-3 min-[1440px]:flex-row">
        {side.chats && <Panel title="Conversations" className="min-w-0 shrink-0 overflow-y-auto max-[1440px]:max-h-56 min-[1440px]:w-56"
          action={<button type="button" className="btn" disabled={busy} onClick={() => { speech.cancel(); setStopped(''); keep({ chat: undefined, messages: [] }) }}>New</button>}>
          <Problem retry={() => void chats.reload()}>{chats.error}</Problem>
          {!chats.data && !chats.error && <Loading what="Loading conversations" />}
          {chats.data?.length === 0 && <p className="text-dim">None yet.</p>}
          <ul className="space-y-1">
            {chats.data?.map((c) => (
              <li key={c.id}><button type="button" className="w-full rounded-md px-2 py-1.5 text-left hover:bg-raised/60 aria-[current]:bg-raised" aria-current={c.id === chat || undefined}
                disabled={busy} onClick={() => { speech.cancel(); act(() => open(c.id)) }}><span className="block truncate">{c.title}</span><span className="block text-xs text-dim">{when(c.updated_at)}</span></button></li>
            ))}
          </ul>
        </Panel>}

        <Panel title="Conversation" className="flex min-h-0 min-w-0 flex-1 flex-col" action={
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <span role="status">{speech.state !== 'idle' && <Badge tone="accent" live>{speech.state === 'preparing' ? 'Preparing voice' : 'Speaking'}</Badge>}</span>
            {speech.state === 'preparing' && <span className="text-xs text-dim">The first time can take 10 seconds</span>}
            {speech.state !== 'idle' && <button type="button" className="btn" onClick={speech.cancel}>Stop speaking</button>}
            <label className="flex min-w-0 items-center gap-2"><span className="label">Project</span>
              <select className="max-w-56 min-w-0 !py-1.5" value={project} onChange={(e) => keep({ project: e.target.value })}>
                <option value="">No project chosen</option>
                {projects.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select></label>
            <button type="button" className="btn" disabled={stopping.busy} title={name ? `Stops the running work on ${name}` : 'Stops all running work'} onClick={stop}><Icon name="stop" />Stop work</button>
          </div>}>
            {projectId && projects.data && !projects.data.some((p) => p.id === projectId) && <p role="status" className="text-warn">This project is unavailable. Choose a project to continue.</p>}
            <div ref={log} role="log" aria-label="Messages" aria-relevant="additions text" tabIndex={0} className="min-h-0 flex-1 overflow-y-auto rounded-md border border-line/70 bg-ink/25 p-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent">
            {messages.length === 0 && (
              <div className="mx-auto flex max-w-2xl flex-col items-center gap-3 py-2 text-center">
                <Orb mood={mic.state === 'recording' ? 'listening' : busy || mic.state === 'writing' ? 'thinking' : speech.state !== 'idle' ? 'speaking' : 'ready'} />
                <p className="max-w-prose text-dim">Ask how a project is doing, what waits for you, or to create or plan a project. Approvals always need your click in the project page.</p>
                <p className="label">Put a question in the message box</p>
                <div className="flex flex-wrap justify-center gap-2">{starters(name).map((s) => <button key={s} type="button" className="btn text-left" disabled={busy} onClick={() => fill(s)}>{s.endsWith(' ') ? `${s.trim()}…` : s}</button>)}</div>
              </div>
            )}
            <ul className="space-y-2">
              {messages.map((m) => <Entry key={m.id} m={m} busy={busy} canRead={mic.state === 'idle'} onConfirm={() => confirm(m.id)} onRead={() => void speech.speak(m.text)}
                onAgain={m.id === lastMine ? () => fill(m.text, m.spoken) : undefined} />)}
            </ul>
          </div>
          {busy && <p role="status" className="pt-2"><Badge tone="accent" live>Working…</Badge></p>}

          {stopped && <p role="status" className="break-words pt-2">{stopped}</p>}
          <form onSubmit={(e: FormEvent) => { e.preventDefault(); send() }} className="mt-3 space-y-2 border-t border-line pt-3">
            {[projects.error, sending.error, stopping.error, mic.error, speech.error].map((e, i) => <Problem key={i}>{e}</Problem>)}
            <label className="block"><span className="label mb-1 block">Your message</span>
              <textarea ref={box} rows={2} maxLength={4000} value={text} readOnly={busy} aria-describedby="send-help" onKeyDown={enter}
                onChange={(e) => keep({ text: e.target.value, ...(!e.target.value && { spoken: false }) })} /></label>
            {spoken && <p className="text-warn">This is what Dagsmith heard. Correct it if needed, then send it.</p>}
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
              <button type="submit" className="btn-main" disabled={!canSend}>Send</button>
              <button type="button" className="btn touch-none select-none aria-pressed:border-bad aria-pressed:text-bad" aria-pressed={mic.state === 'recording'} aria-describedby="talk-help"
                disabled={!!why || busy}
                onPointerDown={(e) => { if (e.button === 0) { e.currentTarget.setPointerCapture(e.pointerId); talk() } }}
                onPointerUp={mic.release} onPointerCancel={mic.release} onBlur={mic.release} onContextMenu={(e) => e.preventDefault()}
                onKeyDown={(e) => key(e, talk)} onKeyUp={(e) => key(e, mic.release)}
                onClick={(e) => { if (e.detail === 0) (mic.state === 'recording' ? mic.release : talk)() /* a screen reader can only click, so a click switches */ }}>
                <Icon name="mic" />{mic.state === 'recording' ? 'Listening, let go to stop' : mic.state === 'writing' ? 'Writing it down…' : 'Hold to talk'}</button>
              <label className="flex items-center gap-2"><input type="checkbox" className="!w-auto accent-accent" checked={aloud} disabled={!speaks && !aloud}
                onChange={(e) => { setAloud(e.target.checked); if (!e.target.checked) speech.cancel() }} />Read answers aloud</label>
              <span id="send-help" className="text-xs text-dim sm:ml-auto">Enter sends. Shift+Enter makes a new line.</span>
            </div>
            <div className="grid gap-x-6 gap-y-1 text-xs text-dim sm:grid-cols-2">
              <div className="min-w-0">
                <Badge tone={mic.state !== 'idle' ? 'accent' : why ? (voice.data || voice.error ? 'warn' : 'dim') : 'good'} live={mic.state !== 'idle'} open={!!why}>
                  {mic.state === 'recording' ? 'Listening' : mic.state === 'writing' ? 'Writing it down' : voice.error ? 'Microphone status not known' : !voice.data ? 'Checking the microphone'
                    : !voice.data.ready ? 'Microphone not set up' : why ? 'Microphone not usable here' : 'Microphone ready'}</Badge>
                {why && voice.data ? <details><summary className="w-fit hover:text-text">What is missing</summary><p id="talk-help" className="max-h-24 overflow-y-auto break-words">{why}</p></details>
                  : <p id="talk-help" className="break-words">{why || `Hold the button, or Space or Enter on it, for up to ${max} seconds. The recording stays on this computer and is not kept.`}</p>}
              </div>
              {voice.data && <div className="min-w-0">
                <Badge tone={speaks ? 'good' : 'warn'} open={!speaks}>{speaks ? `Voice ready, ${voice.data.speaker}` : 'KokoroTTS is not running'}</Badge>
                {speaks ? <p>Answers are read by KokoroTTS on this computer.</p>
                  : <p className="break-words">Dagsmith has no other voice. It expects KokoroTTS at http://127.0.0.1:7860, or at the port in DAGSMITH_KOKORO_PORT. Start its Docker container, then <button type="button" className="link" onClick={() => void voice.reload()}>check again</button>.</p>}
              </div>}
            </div>
            <p className="text-xs text-dim">Dagsmith reads documents from <a className="link" href="#/knowledge">Knowledge</a>, not from a message.</p>
          </form>
        </Panel>

        {side.facts && <Panel title="Project facts" className="min-w-0 shrink-0 overflow-y-auto max-[1440px]:max-h-56 min-[1440px]:w-72"><ProjectFacts id={project} /></Panel>}
      </div>
    </div>
  )
}
