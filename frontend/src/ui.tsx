import { useState, type FormEvent, type ReactNode } from 'react'
import type { Status } from './api'

export const words = (s: string) => s.charAt(0) + s.slice(1).toLowerCase().replaceAll('_', ' ')
export const when = (iso: string) => new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })

const TONE: Partial<Record<Status, string>> = { COMPLETED: 'text-good', BLOCKED: 'text-bad', AWAITING_APPROVAL: 'text-warn', ARCHIVED: 'text-dim' }
export const StatusText = ({ status }: { status: Status }) => (
  <span className={`whitespace-nowrap font-medium ${TONE[status] ?? 'text-accent'}`}>{words(status)}</span>
)

export function Panel({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="panel min-w-0">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="text-base font-semibold">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}

export function List({ title, items, tone = '' }: { title: string; items: ReactNode[]; tone?: string }) {
  if (!items.length) return null
  return (
    <div><h3 className={`font-semibold ${tone}`}>{title}</h3><ul className="mt-1 list-disc space-y-1 break-words pl-5">{items.map((x, i) => <li key={i}>{x}</li>)}</ul></div>
  )
}

export const Field = ({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) => (
  <label className="block">
    <span className="mb-1 block font-medium">{label}</span>
    {children}
    {hint && <span className="mt-1 block text-dim">{hint}</span>}
  </label>
)

export const Problem = ({ children }: { children?: ReactNode }) =>
  children ? <p role="alert" className="rounded border border-bad/50 bg-bad/10 px-3 py-2 text-bad">{children}</p> : null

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
