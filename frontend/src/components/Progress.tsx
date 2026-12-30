import type { Agent, ProjectWork, Task } from '../api'

export const agentName = (agents: Agent[] | undefined, id: string) => agents?.find((a) => a.id === id)?.name ?? id.replaceAll('_', ' ')

/** Where the latest plan stands, in words: what runs, else what stops it. */
export function stage({ tasks, results }: Pick<ProjectWork, 'tasks' | 'results'>): string {
  const all = (status: Task['status']) => tasks.filter((t) => t.status === status)
  const titles = (found: Task[]) => found.map((t) => t.title).join(', ')
  if (!tasks.length) return 'No plan yet'
  if (all('running').length) return titles(all('running'))
  if (all('failed').length) return `Failed: ${titles(all('failed'))}`
  if (results.some((r) => r.needs_decision)) return 'Waits for your decision on the circuit'
  if (all('blocked').length) return all('blocked')[0].note || `Blocked: ${all('blocked')[0].title}`
  if (all('pending').length) return `Next: ${all('pending')[0].title}`
  if (all('cancelled').length) return 'Stopped'
  return 'All tasks done'
}

/** "7 of 12 tasks done" with a thin bar. Both count the same finished tasks. */
export function Progress({ tasks, label }: { tasks: Task[]; label: string }) {
  const done = tasks.filter((t) => t.status === 'succeeded').length, text = `${done} of ${tasks.length} tasks done`
  return (
    <div>
      <span className="whitespace-nowrap font-mono text-xs">{text}</span>
      <div role="progressbar" aria-label={`Progress of ${label}`} aria-valuemin={0} aria-valuemax={tasks.length} aria-valuenow={done} aria-valuetext={text} className="relative mt-1 h-1.5 overflow-hidden rounded-full bg-line">
        <div className="h-full rounded-full bg-linear-to-r from-accent to-good" style={{ width: `${(100 * done) / tasks.length}%` }} />
        {tasks.some((t) => t.status === 'running') && <div aria-hidden className="absolute inset-y-0 left-0 w-1/3 animate-sweep bg-linear-to-r from-transparent via-ember to-transparent" />}
      </div>
    </div>
  )
}
