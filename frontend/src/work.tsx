import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { call, type ProjectWork, type TaskStatus } from './api'
import { typeName, useNotify } from './ui'

export const isActive = (s: TaskStatus) => s === 'pending' || s === 'running'
export type HardwareRequest = { id: string; project_id: string; project_name: string; kind: 'upload' | 'monitor'; outcome: string; expires_at: string }

type Work = {
  /** Every active project with its latest tasks and results. Undefined until the first answer. */
  projects?: ProjectWork[]
  /** Physical actions that wait for a click in the Safety Center. */
  hardware: HardwareRequest[]
  online: boolean
  error?: string
  reload: () => Promise<void>
}
const Shared = createContext<Work>({ hardware: [], online: true, reload: async () => {} })
/** What Dagsmith is doing now, for every page. One request keeps all of them fresh, so pages do not poll on their own. */
export const useWork = () => useContext(Shared)

const BUSY_MS = 3000, IDLE_MS = 20_000, ANSWER_MS = 20_000

export function WorkProvider({ children }: { children: ReactNode }) {
  const [state, set] = useState<Omit<Work, 'reload'>>({ hardware: [], online: true })
  const say = useNotify()
  const before = useRef<ProjectWork[]>(undefined)

  const asked = useRef(0), answered = useRef(0)
  const reload = useCallback(async () => {
    const mine = ++asked.current, limit = AbortSignal.timeout(ANSWER_MS) // a hung Dagsmith must not look like a working one
    try {
      const [projects, safety] = await Promise.all([call<ProjectWork[]>('/work', 'GET', undefined, limit), call<{ approvals: HardwareRequest[] }>('/hardware/approvals', 'GET', undefined, limit)])
      if (mine < answered.current) return // a newer answer is already on the screen
      answered.current = mine
      for (const p of projects) {
        const old = before.current?.find((x) => x.id === p.id)
        if (!old) continue
        // A task can start and fail between two looks. `attempts` tells a new failure from one that was already reported.
        for (const t of p.tasks) if (t.status === 'failed' && !old.tasks.some((x) => x.id === t.id && x.status === 'failed' && x.attempts === t.attempts)) say(`${p.name}: ${t.title} failed`, 'bad')
        for (const r of p.results) if (r.needs_decision && !old.results.some((x) => x.id === r.id)) say(`${p.name}: ${typeName(r.type)} needs your decision`, 'warn')
        if (old.tasks.some((t) => isActive(t.status)) && p.tasks.length && p.tasks.every((t) => t.status === 'succeeded')) say(`${p.name}: all tasks are done`, 'good')
      }
      before.current = projects
      set({ projects, hardware: safety.approvals.filter((a) => a.outcome === 'pending' || a.outcome === 'approved'), online: true })
    } catch (e) {
      if (mine < answered.current) return
      answered.current = mine
      const error = (e as Error).message
      set((s) => ({ ...s, error, online: !/is not running|does not answer/.test(error) }))
    }
  }, [say])

  const busy = state.projects?.some((p) => p.tasks.some((t) => isActive(t.status)))
  useEffect(() => void reload(), [reload])
  useEffect(() => {
    const look = () => { if (!document.hidden && answered.current === asked.current) void reload() } // one at a time on a busy computer
    const timer = setInterval(look, busy ? BUSY_MS : IDLE_MS)
    document.addEventListener('visibilitychange', look)
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', look) }
  }, [busy, reload])

  return <Shared.Provider value={{ ...state, reload }}>{children}</Shared.Provider>
}
