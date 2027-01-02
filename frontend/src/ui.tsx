import { createContext, useCallback, useContext, useEffect, useId, useLayoutEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import type { Status, TaskStatus } from './api'
import { PageArt, type Art } from './components/PageArt'

export const words = (s: string) => s.charAt(0) + s.slice(1).toLowerCase().replaceAll('_', ' ')
export const when = (iso: string) => new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
/** "3 min ago" for recent moments, the date for older ones. */
export function ago(iso: string) {
  const minutes = Math.round((Date.now() - Date.parse(iso)) / 60_000)
  return minutes < 1 ? 'just now' : minutes < 60 ? `${minutes} min ago` : minutes < 1440 ? `${Math.round(minutes / 60)} h ago` : when(iso)
}
/** "ConceptReport" -> "Concept report" */
export const typeName = (type: string) => words(type.replace(/([a-z])([A-Z])/g, '$1 $2'))

// --- status ---

export type Tone = 'good' | 'warn' | 'bad' | 'accent' | 'dim'
const TONE: Record<Tone, string> = { good: 'text-good', warn: 'text-warn', bad: 'text-bad', accent: 'text-accent', dim: 'text-dim' }

/** A status always has words. The shape and color only help to find it: filled = settled, ring = open, pulsing ring = working. */
export function Badge({ tone, live = false, open = false, children }: { tone: Tone; live?: boolean; open?: boolean; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap font-medium ${live ? 'text-ember' : TONE[tone]}`}>
      <span aria-hidden className={`size-2 shrink-0 rounded-full border border-current ${open || live ? '' : 'bg-current'} ${live ? 'animate-pulse-slow shadow-[0_0_10px_1px_currentColor] ring-2 ring-current/30' : ''}`} />
      {children}
    </span>
  )
}

const PROJECT: Partial<Record<Status, Tone>> = { COMPLETED: 'good', BLOCKED: 'bad', AWAITING_APPROVAL: 'warn', ARCHIVED: 'dim', IDEA: 'dim' }
export const StatusText = ({ status }: { status: Status }) => <Badge tone={PROJECT[status] ?? 'accent'} open={status !== 'COMPLETED'}>{words(status)}</Badge>

export const TASK: Record<TaskStatus, { label: string; tone: Tone }> = {
  pending: { label: 'Waiting', tone: 'dim' }, running: { label: 'Working…', tone: 'accent' }, succeeded: { label: 'Done', tone: 'good' },
  failed: { label: 'Failed', tone: 'bad' }, blocked: { label: 'Blocked', tone: 'warn' }, cancelled: { label: 'Stopped', tone: 'dim' },
}
export const TaskBadge = ({ status }: { status: TaskStatus }) => (
  <Badge tone={TASK[status].tone} live={status === 'running'} open={status === 'pending' || status === 'blocked'}>{TASK[status].label}</Badge>
)

// --- layout ---

export function Page({ title, about, action, art, children }: { title: string; about?: ReactNode; action?: ReactNode; art?: Art; children: ReactNode }) {
  return (
    <div className="animate-rise space-y-5">
      <div className={`relative flex flex-wrap items-center justify-between gap-3 lg:flex-nowrap ${art ? 'min-h-28 overflow-hidden rounded-xl border border-accent/25 bg-linear-to-r from-panel to-accent/10 px-5 py-4' : ''}`}>
        {art && <PageArt art={art} aside={!!action} />}
        <div className={`relative min-w-0 ${art ? 'max-w-2xl' : ''}`}><h1 className="break-words">{title}</h1>{about && <div className="text-dim">{about}</div>}</div>
        {action && <div className="relative flex shrink-0 flex-wrap items-center gap-2">{action}</div>}
      </div>
      {children}
    </div>
  )
}

export function Panel({ title, action, children, className = '' }: { title: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`panel min-w-0 ${className}`}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2>{title}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}

/** Tabs with arrow keys. Only the chosen tab's content is on the page. */
export function Tabs({ label, tabs, value, onChange }: {
  label: string; value: string; onChange: (id: string) => void; tabs: { id: string; label: string; note?: ReactNode; content: ReactNode }[]
}) {
  const base = useId()
  const now = tabs.find((t) => t.id === value) ?? tabs[0]
  const move = (e: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key] ?? 0
    if (!step && e.key !== 'Home' && e.key !== 'End') return
    e.preventDefault()
    const next = e.key === 'Home' ? tabs[0] : e.key === 'End' ? tabs[tabs.length - 1]
      : tabs[(tabs.indexOf(now) + step + tabs.length) % tabs.length]
    if (!next) return
    onChange(next.id)
    document.getElementById(`${base}-${next.id}`)?.focus()
  }
  useEffect(() => { document.getElementById(`${base}-${now?.id}`)?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' }) }, [base, now?.id])
  if (!now) return null
  return (
    <div>
      <div role="tablist" aria-label={label} aria-orientation="horizontal" onKeyDown={move} className="relative flex gap-1 overflow-x-auto overflow-y-hidden border-b border-line">
        {tabs.map((t) => (
          <button key={t.id} id={`${base}-${t.id}`} type="button" role="tab" aria-selected={t === now} aria-controls={`${base}-panel`} tabIndex={t === now ? 0 : -1} onClick={() => onChange(t.id)}
            className="-mb-px inline-flex shrink-0 items-center gap-2 border-b-2 border-transparent px-3 py-2 text-dim transition-colors hover:text-text focus-visible:-outline-offset-2 aria-selected:border-accent aria-selected:font-semibold aria-selected:text-text">
            {t.label}{t.note}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${base}-panel`} aria-labelledby={`${base}-${now.id}`} className="pt-4">{now.content}</div>
    </div>
  )
}

/** A question that must be answered before going on. Escape and Cancel both mean no. */
export function Confirm({ title, children, yes, danger = false, onYes, onNo }: { title: string; children: ReactNode; yes: string; danger?: boolean; onYes: () => void; onNo: () => void }) {
  const box = useRef<HTMLDialogElement>(null)
  useLayoutEffect(() => {
    const d = box.current
    d?.showModal?.()
    return () => d?.close?.() // gives the keyboard focus back to where it was
  }, [])
  return (
    <dialog ref={box} aria-label={title} onCancel={onNo} className="m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-md overflow-y-auto rounded-lg border border-line bg-panel p-5 text-text backdrop:bg-ink/80">
      <h2 className="text-base">{title}</h2>
      <div className="mt-2 text-dim">{children}</div>
      <div className="mt-5 flex justify-end gap-2">
        <button type="button" autoFocus className="btn" onClick={onNo}>Cancel</button>
        <button type="button" className={danger ? 'btn border-bad/60 text-bad' : 'btn-main'} onClick={onYes}>{yes}</button>
      </div>
    </dialog>
  )
}

export function List({ title, items, tone = '' }: { title: string; items: ReactNode[]; tone?: string }) {
  if (!items.length) return null
  return (
    <div><h3 className={`font-semibold ${tone}`}>{title}</h3><ul className="mt-1 list-disc space-y-1 break-words pl-5 marker:text-dim">{items.map((x, i) => <li key={i}>{x}</li>)}</ul></div>
  )
}

export const Field = ({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) => (
  <label className="block">
    <span className="mb-1 block font-medium">{label}</span>
    {children}
    {hint && <span className="mt-1 block text-dim">{hint}</span>}
  </label>
)

/** Name and value pairs. `mono` is for identifiers and measurements. */
export const Facts = ({ rows, mono = false }: { rows: [string, ReactNode][]; mono?: boolean }) => (
  <dl className="divide-y divide-line/60">
    {rows.map(([name, value]) => (
      <div key={name} className="flex justify-between gap-4 py-1.5"><dt className="shrink-0 text-dim">{name}</dt><dd className={`min-w-0 break-words text-right ${mono ? 'font-mono text-xs leading-5' : ''}`}>{value}</dd></div>
    ))}
  </dl>
)

// --- loading, empty, error ---

export const Problem = ({ children, retry }: { children?: ReactNode; retry?: () => void }) =>
  children ? <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-bad/50 bg-bad/10 px-3 py-2 text-bad"><p className="min-w-0 break-words">{children}</p>
    {retry && <button type="button" className="btn" onClick={retry}>Try again</button>}</div> : null

export const Empty = ({ children, action }: { children: ReactNode; action?: ReactNode }) => (
  <div className="rounded-md border border-dashed border-line px-4 py-6 text-center text-dim"><div className="mx-auto max-w-prose">{children}</div>{action && <div className="mt-3">{action}</div>}</div>
)

export const Loading = ({ what = 'Loading', lines = 3 }: { what?: string; lines?: number }) => (
  <div role="status" className="space-y-2"><span className="sr-only">{what}…</span>
    {Array.from({ length: lines }, (_, i) => <div key={i} aria-hidden className="h-4 animate-pulse-slow rounded bg-raised" style={{ width: `${95 - i * 17}%` }} />)}</div>
)

// --- short messages in the corner ---

type Note = { id: number; text: string; tone: Tone }
const Say = createContext<(text: string, tone?: Tone) => void>(() => {})
/** `const say = useNotify(); say('Saved', 'good')`. For things that finished. Errors belong next to what failed, in `Problem`. */
export const useNotify = () => useContext(Say)

export function Notifications({ children }: { children: ReactNode }) {
  const [notes, set] = useState<Note[]>([])
  const drop = useCallback((id: number) => set((all) => all.filter((n) => n.id !== id)), [])
  const say = useCallback((text: string, tone: Tone = 'accent') => {
    const id = Date.now() + Math.random()
    set((all) => [...all.slice(-3), { id, text, tone }])
    setTimeout(drop, 7000, id)
  }, [drop])
  return (
    <Say.Provider value={say}>
      {children}
      <ul role="status" className="fixed right-4 bottom-4 z-50 w-80 max-w-[calc(100vw-2rem)] space-y-2">
        {notes.map((n) => (
          <li key={n.id} className="flex items-start justify-between gap-3 rounded-md border border-line bg-raised px-3 py-2 shadow-lg shadow-ink"><span className="min-w-0 whitespace-normal break-words"><Badge tone={n.tone}><span className="whitespace-normal">{n.text}</span></Badge></span>
            <button type="button" className="text-dim hover:text-text" aria-label="Close message" onClick={() => drop(n.id)}>×</button></li>
        ))}
      </ul>
    </Say.Provider>
  )
}

/** Runs an action once at a time and keeps its error, for buttons and forms. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string>()
  const run = async (work: () => Promise<unknown>) => {
    setBusy(true)
    setError(undefined)
    try {
      await work()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const submit = (work: (form: Record<string, string>) => Promise<unknown>) => (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    void run(() => work(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>))
  }
  return { busy, error, run, submit }
}
