import { useEffect, useRef, useState } from 'react'
import type { Agent, Task } from '../api'
import { TASK, TaskBadge } from '../ui'
import { AgentIcon, familyColor } from './Family'

const W = 176, H = 72, GAP_X = 40, GAP_Y = 12
const BORDER = { good: 'border-good/50', warn: 'border-warn/60', bad: 'border-bad/70', accent: 'border-accent', dim: 'border-line' }

/** Column of each task: one after the last thing it needs. Unknown or circular needs are ignored. */
export function columns(tasks: Pick<Task, 'key' | 'needs'>[]): Map<string, number> {
  const byKey = new Map(tasks.map((t) => [t.key, t])), out = new Map<string, number>()
  const visit = (key: string, seen: string[]): number => {
    if (out.has(key)) return out.get(key)!
    const needs = byKey.get(key)!.needs.filter((n) => byKey.has(n) && !seen.includes(n))
    const column = needs.length ? 1 + Math.max(...needs.map((n) => visit(n, [...seen, key]))) : 0
    out.set(key, column)
    return column
  }
  tasks.forEach((t) => visit(t.key, [t.key]))
  return out
}

/** Leaves out a line when a longer way already shows it: research -> circuit -> firmware makes research -> firmware noise. */
function directNeeds(tasks: Task[]): Map<string, string[]> {
  const byKey = new Map(tasks.map((t) => [t.key, t]))
  const before = (key: string, seen = new Set<string>()): Set<string> => {
    for (const n of byKey.get(key)?.needs ?? []) if (!seen.has(n)) { seen.add(n); before(n, seen) }
    return seen
  }
  return new Map(tasks.map((t) => [t.key, t.needs.filter((n) => byKey.has(n) && !t.needs.some((other) => other !== n && before(other).has(n)))]))
}

/** The real plan of a project: who works, who waits for whom. Every box is a button when `onSelect` is given. */
export function WorkflowGraph({ tasks, agents, selected, onSelect }: { tasks: Task[]; agents?: Agent[]; selected?: string; onSelect?: (task: Task) => void }) {
  const column = columns(tasks), rows: number[] = []
  const place = new Map(tasks.map((t) => {
    const c = column.get(t.key)!
    rows[c] = (rows[c] ?? 0) + 1
    return [t.key, { x: c * (W + GAP_X), row: rows[c] - 1, c }]
  }))
  const tallest = Math.max(1, ...rows)
  const y = (key: string) => { const p = place.get(key)!; return (p.row + (tallest - rows[p.c]) / 2) * (H + GAP_Y) }
  const width = rows.length * (W + GAP_X) - GAP_X, height = tallest * (H + GAP_Y) - GAP_Y
  const lines = directNeeds(tasks)
  const Box = onSelect ? 'button' : 'div'
  // Bring the task that matters now into view: the chosen one, else what runs, failed or comes next.
  const now = tasks.find((t) => t.id === selected) ?? (['running', 'failed', 'pending'] as const).map((s) => tasks.find((t) => t.status === s)).find(Boolean)
  const box = useRef<HTMLDivElement>(null), left = now && place.get(now.key)!.x
  const [room, setRoom] = useState(0)
  useEffect(() => {
    const size = window.ResizeObserver && new ResizeObserver(([e]) => setRoom(e.contentRect.width))
    size?.observe(box.current!)
    return () => size?.disconnect()
  }, [])
  const zoom = room ? Math.min(1, Math.max(0.68, room / width)) : 1 // smaller would be hard to read, so then it scrolls
  useEffect(() => {
    if (box.current && left !== undefined) box.current.scrollLeft = left * zoom - (box.current.clientWidth - W * zoom) / 2
  }, [left, zoom])
  return (
    <div ref={box} className="overflow-x-auto p-1" tabIndex={onSelect ? undefined : 0} role="group" aria-label="Workflow of this plan">
      <div className="relative" style={{ width, height, zoom }}>
        <svg aria-hidden className="absolute inset-0" width={width} height={height} fill="none">
          {tasks.flatMap((t) => lines.get(t.key)!.map((n) => {
            const from = place.get(n)!, x1 = from.x + W, y1 = y(n) + H / 2, x2 = place.get(t.key)!.x, y2 = y(t.key) + H / 2, mid = x2 - GAP_X / 2
            return <path key={`${n}-${t.key}`} d={`M${x1} ${y1}H${mid}V${y2}H${x2}`} className={t.status === 'running' ? 'stroke-ember' : t.status === 'succeeded' ? 'stroke-good/50' : 'stroke-line'} strokeWidth="1.5" />
          }))}
        </svg>
        <ol>
          {tasks.map((t) => (
            <li key={t.id} className="absolute" style={{ left: place.get(t.key)!.x, top: y(t.key), width: W, height: H }}>
              <Box {...(onSelect ? { type: 'button' as const, onClick: () => onSelect(t), 'aria-pressed': selected === undefined ? undefined : selected === t.id } : {})} title={t.title} style={{ borderLeft: `3px solid ${familyColor(t.agent)}` }}
                className={`block size-full overflow-hidden rounded-md border bg-raised px-2.5 py-1.5 text-left text-xs transition-colors ${t.status === 'running' ? 'border-ember shadow-[0_0_1.25rem_-0.25rem_var(--color-ember)]' : BORDER[TASK[t.status].tone]} ${onSelect ? 'hover:bg-line/60' : ''} ${selected === t.id ? 'ring-2 ring-accent' : ''}`}>
                <span className="flex items-center gap-1.5 font-medium"><AgentIcon agent={t.agent} className="size-3.5" /><span className="truncate">{t.title}</span></span>
                <span className="block truncate text-dim">{agents?.find((a) => a.id === t.agent)?.name ?? t.agent.replaceAll('_', ' ')}</span>
                <TaskBadge status={t.status} />
              </Box>
            </li>
          ))}
        </ol>
      </div>
    </div>
  )
}
