import type { ReactNode } from 'react'
import { useLoad, useOnChange, type Agent, type LogEvent, type Overview, type ProjectWork, type Settings } from '../api'
import { NewProjectForm } from '../components/NewProjectForm'
import { agentName, Progress, stage } from '../components/Progress'
import { WorkflowGraph } from '../components/WorkflowGraph'
import { ago, Badge, Empty, Facts, Loading, Page, Panel, Problem, StatusText, typeName, when, words, type Tone } from '../ui'
import { isActive, useWork } from '../work'

const ACTIONS: Record<string, string> = {
  'project.create': 'Project created', 'project.update': 'Project changed', 'provider.create': 'AI provider added',
  'provider.update': 'AI provider changed', 'provider.delete': 'AI provider removed', 'model.set': 'Model chosen',
  'model.delete': 'Model removed', 'settings.update': 'Settings saved', 'plan.start': 'Planning started', 'plan.cancel': 'Planning stopped',
  'task.retry': 'Task tried again', 'task.fail': 'Task failed', 'artifact.create': 'Document written',
  'approval.approve': 'You approved', 'approval.reject': 'You rejected', 'tool.run': 'Program run', 'datasheet.read': 'Datasheet read', 'backup.create': 'Backup made', 'knowledge.add': 'Document added', 'knowledge.delete': 'Document deleted',
  'hardware.list': 'Boards listed', 'hardware.request': 'Hardware approval asked', 'hardware.approve': 'You approved hardware work', 'hardware.reject': 'You rejected hardware work',
  'hardware.void': 'Hardware approval voided', 'hardware.start': 'Hardware work started', 'hardware.finish': 'Hardware work ended', 'bench.report': 'Bench result reported by you',
}

/** `projects` adds the project name to each line, for lists that mix projects. */
export function EventList({ events, projects }: { events: LogEvent[]; projects?: ProjectWork[] }) {
  if (!events.length) return <p className="text-dim">Nothing has happened yet.</p>
  return (
    <ul className="divide-y divide-line/60">
      {events.map((e) => {
        const label = ACTIONS[e.action] ?? e.action, project = projects?.find((p) => p.id === e.project_id)
        return (
          <li key={e.id} className="py-2">
            <div className="flex justify-between gap-3">
              {e.outcome === 'failed' ? <Badge tone="bad">{e.action === 'task.fail' ? label : `${label}, failed`}</Badge> : <span className="font-medium">{label}</span>}
              <time className="shrink-0 text-xs leading-5 text-dim" dateTime={e.at} title={when(e.at)}>{ago(e.at)}</time>
            </div>
            {project && <a className="link block truncate text-xs" href={`#/projects/${project.id}`}>{project.name}</a>}
            {e.detail && <p className="break-words text-xs text-dim">{e.detail}</p>}
          </li>
        )
      })}
    </ul>
  )
}

/** How long a task has been running. */
function runs(since: string) {
  const minutes = Math.floor((Date.now() - Date.parse(since)) / 60_000)
  return minutes < 1 ? 'less than 1 min' : minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`
}

type Waiting = { key: string; tone: Tone; what: string; where?: string; note?: string; link: string; action: string }

function Attention({ items }: { items: Waiting[] }) {
  if (!items.length) return <p><Badge tone="good">Nothing waits for you</Badge></p>
  return (
    <Panel title="Needs your attention" action={<span className="font-mono text-xs text-dim">{items.length}</span>}>
      <ul className="grid max-h-56 gap-x-8 overflow-y-auto xl:grid-cols-2">
        {items.map((i) => (
          <li key={i.key} className="flex items-start justify-between gap-3 border-t border-line/60 py-2">
            <div className="min-w-0">
              <Badge tone={i.tone} open={i.tone === 'warn'}><span className="whitespace-normal break-words">{i.what}</span></Badge>
              {(i.where || i.note) && <p className="break-words pl-3.5 text-xs text-dim">{[i.where, i.note].filter(Boolean).join(': ')}</p>}
            </div>
            <a className="link shrink-0" href={i.link}>{i.action}</a>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

function ActiveProject({ project: p, agents }: { project: ProjectWork; agents?: Agent[] }) {
  const working = p.tasks.some((t) => t.status === 'running')
  return (
    <Panel title={working ? 'Active project' : 'Latest project'} action={<StatusText status={p.status} />}>
      <div className="grid items-start gap-x-8 gap-y-3 md:grid-cols-[minmax(0,1fr)_14rem]">
        <div className="min-w-0">
          <a className="link break-words text-base font-semibold" href={`#/projects/${p.id}`}>{p.name}</a>
          <p className="break-words"><span className="text-dim">{working ? 'Working on: ' : 'Now: '}</span>{stage(p)}</p>
        </div>
        <Progress tasks={p.tasks} label={p.name} />
      </div>
      <div className="mt-4"><WorkflowGraph tasks={p.tasks} agents={agents} onSelect={() => { location.hash = `#/projects/${p.id}/plan` }} /></div>
    </Panel>
  )
}

const Rows = ({ children }: { children: ReactNode }) => <ul className="divide-y divide-line/60">{children}</ul>

export function CommandCenter() {
  const { projects, hardware, error, reload } = useWork()
  const overview = useLoad<Overview>('/overview')
  const agents = useLoad<Agent[]>('/agents')
  const events = useLoad<LogEvent[]>('/events?limit=8')
  const settings = useLoad<Settings>('/settings')
  // Usage and events change with the work, so they follow its rhythm instead of polling on their own.
  const stamp = projects?.map((p) => `${p.id} ${p.updated_at} ${p.results.length} ${p.tasks.map((t) => t.status)}`).join() ?? ''
  useOnChange(stamp, () => { void overview.reload(); void events.reload() })
  const o = overview.data
  const problem = error ?? overview.error ?? events.error ?? agents.error

  const waiting: Waiting[] = [
    ...(projects ?? []).flatMap((p) => p.results.filter((r) => r.needs_decision).map((r): Waiting => (
      { key: r.id, tone: 'warn', what: `${typeName(r.type)} needs your decision`, where: p.name, note: `version ${r.version}`, link: `#/projects/${p.id}/design`, action: 'Look at the design' }))),
    ...hardware.map((h): Waiting => ({
      key: h.id, tone: 'warn', what: `${h.kind === 'upload' ? 'Load firmware' : 'Listen to the board'}: ${h.outcome === 'approved' ? 'approved, not started yet' : 'needs your decision'}`,
      where: h.project_name, link: '#/safety', action: 'Open the safety center' })),
    ...(projects ?? []).flatMap((p) => p.tasks.filter((t) => t.status === 'failed').map((t): Waiting => (
      { key: t.id, tone: 'bad', what: `Failed: ${t.title}`, where: p.name, note: t.note, link: `#/projects/${p.id}/plan`, action: 'Open the plan' }))),
    ...(o && !o.default_model ? [{ key: 'model', tone: 'warn' as const, what: 'No AI model is chosen', note: 'Agents that need a model cannot work', link: '#/settings', action: 'Choose a model' }] : []),
  ]
  const active = projects?.find((p) => p.tasks.some((t) => isActive(t.status))) ?? projects?.find((p) => p.tasks.length)
  const working = projects?.flatMap((p) => p.tasks.filter((t) => t.status === 'running').map((t) => ({ p, t }))) ?? []
  const results = projects?.flatMap((p) => p.results.map((r) => ({ p, r }))).sort((a, b) => Date.parse(b.r.created_at) - Date.parse(a.r.created_at)).slice(0, 6) ?? []

  return (
    <Page title="Command center" about={settings.data?.operator_name && `Welcome back, ${settings.data.operator_name}`}>
      <Problem retry={() => { void reload(); void overview.reload(); void events.reload(); void agents.reload() }}>{problem}</Problem>
      {(waiting.length > 0 || (projects && o && !problem)) && <Attention items={waiting} />}
      <details className="panel !py-2.5" open={projects?.length === 0}>
        <summary><h2 className="inline">Start an invention</h2></summary>
        <div className="pt-3 pb-1.5"><NewProjectForm /></div>
      </details>
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_22rem] 2xl:grid-cols-[minmax(0,1fr)_23rem_23rem]">
        <div className="min-w-0 space-y-4">
          {!projects && !error && <Panel title="Active project"><Loading what="Loading projects" /></Panel>}
          {active && <ActiveProject project={active} agents={agents.data} />}
          {projects && (
            <Panel title="Recent projects" action={<a className="link" href="#/projects">All projects</a>}>
              {!projects.length && <Empty>No projects yet. Create the first one above.</Empty>}
              <Rows>
                {projects.slice(0, 6).map((p) => (
                  <li key={p.id} className="grid gap-x-4 gap-y-1 py-2 md:grid-cols-[minmax(0,1fr)_10rem_9rem]">
                    <div className="min-w-0"><a className="block truncate font-medium hover:text-accent" href={`#/projects/${p.id}`}>{p.name}</a><p className="truncate text-xs text-dim" title={stage(p)}>{stage(p)}</p></div>
                    <StatusText status={p.status} />
                    {p.tasks.length > 0 && <Progress tasks={p.tasks} label={p.name} />}
                  </li>
                ))}
              </Rows>
            </Panel>
          )}
        </div>
        <div className="min-w-0 space-y-4">
          {projects && (
            <Panel title="Agents working now">
              {!working.length && <p className="text-dim">No agent is working.</p>}
              <Rows>
                {working.map(({ p, t }) => (
                  <li key={t.id} className="py-2">
                    <div className="flex justify-between gap-3"><Badge tone="accent" live>{agentName(agents.data, t.agent)}</Badge>
                      {t.started_at && <span className="shrink-0 font-mono text-xs leading-5 text-dim">{runs(t.started_at)}</span>}</div>
                    <p className="break-words">{t.title}</p>
                    <a className="link block truncate text-xs" href={`#/projects/${p.id}/plan`}>{p.name}</a>
                  </li>
                ))}
              </Rows>
            </Panel>
          )}
          {projects && (
            <Panel title="Recent results">
              {!results.length && <p className="text-dim">No results yet.</p>}
              <Rows>
                {results.map(({ p, r }) => (
                  <li key={r.id} className="py-2">
                    <div className="flex justify-between gap-3"><a className="link min-w-0 truncate font-medium" href={`#/workspace/${p.id}/${r.id}`}>{typeName(r.type)} <span className="font-mono text-xs">v{r.version}</span></a>
                      <time className="shrink-0 text-xs leading-5 text-dim" dateTime={r.created_at} title={when(r.created_at)}>{ago(r.created_at)}</time></div>
                    <div className="flex justify-between gap-3 text-xs"><span className="min-w-0 truncate text-dim">{p.name}</span>
                      <span className={`shrink-0 first-letter:uppercase ${r.state === 'problems_found' ? 'text-bad' : r.state === 'partly_confirmed' ? 'text-warn' : ''}`}>{words(r.state)}</span></div>
                  </li>
                ))}
              </Rows>
            </Panel>
          )}
        </div>
        <div className="grid min-w-0 items-start gap-4 xl:col-span-2 xl:grid-cols-2 2xl:col-span-1 2xl:grid-cols-1">
          <Panel title="Recent activity">{events.data ? <EventList events={events.data} projects={projects} /> : !events.error && <Loading what="Loading activity" />}</Panel>
          <Panel title="System">
            {o ? (
              <Facts rows={[
                ['AI model', o.default_model ?? <a key="m" className="text-warn underline" href="#/settings">Choose a model</a>],
                ['AI requests', o.ai_usage.calls.toLocaleString()],
                ['Tokens in / out', `${o.ai_usage.tokens_in.toLocaleString()} / ${o.ai_usage.tokens_out.toLocaleString()}`],
                ['Known AI cost', (o.ai_usage.cost_usd === null ? 'No prices set' : `$${o.ai_usage.cost_usd.toFixed(4)}`)
                  + (o.ai_usage.cost_usd !== null && o.ai_usage.calls_without_price > 0 ? `, ${o.ai_usage.calls_without_price} requests have no price` : '')],
                ['Free disk space', `${o.system.disk_free_gb} GB`],
                ['Computer', o.system.os],
              ]} />
            ) : !overview.error && <Loading what="Loading system facts" />}
            <p className="mt-2 text-xs text-dim">Dagsmith does not measure processor, memory, graphics card or temperature.</p>
          </Panel>
        </div>
      </div>
    </Page>
  )
}
