import { lazy, Suspense, type ReactNode } from 'react'
import { useLoad, useOnChange, type Agent, type Capability, type LogEvent, type ModelConfig, type Overview, type ProjectWork, type ProviderHealth, type Settings, type Task } from '../api'
import { NewProjectForm } from '../components/NewProjectForm'
import { agentName, Progress, stage } from '../components/Progress'
import { PROOF } from '../components/Proof'
import { WorkflowGraph } from '../components/WorkflowGraph'
import { kindOfProject } from '../lifecycle'
import { ago, Badge, Empty, Facts, Loading, Panel, Problem, StatusText, TASK, typeName, when, words, type Tone } from '../ui'
import { isActive, useWork } from '../work'
import { activity } from './AgentCenter'

const CoreHologram = lazy(() => import('../components/hologram/CoreHologram').then((m) => ({ default: m.CoreHologram })).catch(() => ({ default: () => null })))

const ACTIONS: Record<string, string> = {
  'project.create': 'Project created', 'project.update': 'Project changed', 'provider.create': 'AI provider added',
  'provider.update': 'AI provider changed', 'provider.delete': 'AI provider removed', 'model.set': 'Model chosen',
  'model.delete': 'Model removed', 'settings.update': 'Settings saved', 'plan.start': 'Planning started', 'plan.cancel': 'Planning stopped',
  'task.retry': 'Task tried again', 'task.redo': 'Task asked for again', 'plan.interrupted': 'Work was interrupted', 'tool.check': 'Tool tested', 'electronics.run': 'Circuit simulated', 'task.fail': 'Task failed', 'artifact.create': 'Document written',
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

const CHECKS = [['SimulationReport', 'Simulation'], ['TestReport', 'Logic tests on this computer'], ['AuditReport', 'Audit on paper']]
const COUNTED = ['running', 'pending', 'succeeded', 'failed', 'blocked'] as const

const Rows = ({ children }: { children: ReactNode }) => <ul className="divide-y divide-line/60">{children}</ul>

export function CommandCenter() {
  const { projects, hardware, error, reload } = useWork()
  const overview = useLoad<Overview>('/overview')
  const agents = useLoad<Agent[]>('/agents')
  const events = useLoad<LogEvent[]>('/events?limit=8')
  const settings = useLoad<Settings>('/settings')
  const tools = useLoad<Capability[]>('/capabilities')
  const models = useLoad<ModelConfig[]>('/models')
  const providers = useLoad<ProviderHealth[]>('/providers/health')
  // Usage and events change with the work, so they follow its rhythm instead of polling on their own.
  const stamp = projects?.map((p) => `${p.id} ${p.updated_at} ${p.results.length} ${p.tasks.map((t) => t.status)}`).join() ?? ''
  useOnChange(stamp, () => { void overview.reload(); void events.reload(); void models.reload(); void providers.reload() })
  const o = overview.data
  const defaultModel = models.data?.find((m) => m.role === 'default')
  const provider = providers.data?.find((p) => p.id === defaultModel?.provider_id)
  const providerStatus = !provider ? 'Not known' : provider.key_refused ? 'Key refused'
    : provider.reachable === false ? 'Last request failed' : provider.reachable === true ? 'Last request reached provider' : 'Not checked yet'
  const docker = tools.data?.find((t) => t.id === 'docker')
  const problem = error ?? overview.error ?? events.error ?? agents.error

  const results = projects?.flatMap((p) => p.results.map((r) => ({ p, r }))).sort((a, b) => Date.parse(b.r.created_at) - Date.parse(a.r.created_at)) ?? []

  const waiting: Waiting[] = [
    ...(projects ?? []).flatMap((p) => p.results.filter((r) => r.needs_decision).map((r): Waiting => (
      { key: r.id, tone: 'warn', what: `${typeName(r.type)} needs your decision`, where: p.name, note: `version ${r.version}`, link: `#/projects/${p.id}/design`, action: 'Look at the design' }))),
    ...hardware.map((h): Waiting => ({
      key: h.id, tone: 'warn', what: `${h.kind === 'upload' ? 'Load firmware' : 'Listen to the board'}: ${h.outcome === 'approved' ? 'approved, not started yet' : 'needs your decision'}`,
      where: h.project_name, link: '#/safety', action: 'Open the safety center' })),
    ...(projects ?? []).flatMap((p) => p.tasks.filter((t) => t.status === 'failed').map((t): Waiting => (
      { key: t.id, tone: 'bad', what: `Failed: ${t.title}`, where: p.name, note: t.note, link: `#/projects/${p.id}/plan`, action: 'Open the plan' }))),
    ...(projects ?? []).flatMap((p): Waiting[] => {
      const audit = results.find((x) => x.p === p && x.r.type === 'AuditReport')?.r
      return audit?.state === 'problems_found' ? [{ key: audit.id, tone: 'bad', what: 'The audit found problems', where: p.name, note: `version ${audit.version}`, link: `#/workspace/${p.id}/${audit.id}`, action: 'Read the audit' }] : []
    }),
    ...(projects ?? []).flatMap((p): Waiting[] => {
      const blocked = p.tasks.filter((t) => t.status === 'blocked') // one line per project: one cause often blocks many
      return blocked.length ? [{ key: `blocked ${p.id}`, tone: 'warn', what: `${blocked.length} ${blocked.length === 1 ? 'task is' : 'tasks are'} blocked`, where: p.name, note: blocked[0].note, link: `#/projects/${p.id}/plan`, action: 'Open the plan' }] : []
    }),
    ...(o && !o.default_model ? [{ key: 'model', tone: 'warn' as const, what: 'No AI model is chosen', note: 'Agents that need a model cannot work', link: '#/settings', action: 'Choose a model' }] : []),
  ]
  const active = projects?.find((p) => p.tasks.some((t) => isActive(t.status))) ?? projects?.find((p) => p.tasks.length)
  const unplanned = projects?.find((p) => !p.tasks.length)
  const working = projects?.flatMap((p) => p.tasks.filter((t) => t.status === 'running').map((t) => ({ p, t }))) ?? []
  const count = (status: Task['status']) => projects?.flatMap((p) => p.tasks).filter((t) => t.status === status).length ?? 0
  const ready = agents.data?.filter((a) => a.ready)
  const headline = !projects ? (error ? 'Not connected' : 'Connecting') : working.length ? `${working.length} ${working.length === 1 ? 'agent' : 'agents'} at the forge`
    : waiting.length ? `${waiting.length} ${waiting.length === 1 ? 'thing needs' : 'things need'} you` : projects.length ? 'The forge is ready' : 'What will you build?'
  // Who hands work to whom in the plan shown below. The key of a task leads to its agent.
  const links = active?.tasks.flatMap((t) => t.needs.flatMap((key) => {
    const from = active.tasks.find((x) => x.key === key)?.agent
    return from && from !== t.agent ? [{ from, to: t.agent, live: t.status === 'running' }] : []
  })) ?? []

  return (
    <div className="animate-rise space-y-5">
      <section aria-label="Dagsmith now" className="relative grid overflow-hidden rounded-xl border border-line bg-ink/60 lg:min-h-[27rem] lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
        <div className="relative z-10 flex flex-col justify-center gap-5 p-6 lg:p-8">
          <div>
            <h1 className="!text-base !font-medium text-dim">Command center</h1>
            <p className="font-display text-4xl leading-tight font-semibold text-balance xl:text-5xl">{headline}</p>
            <p className="mt-3 max-w-prose text-dim">{settings.data?.operator_name && `Welcome back, ${settings.data.operator_name}. `}{active && (working.length ? `Working on: ${stage(active)}` : `${active.name}: ${stage(active)}`)}</p>
          </div>
          <details className="group" open={projects?.length === 0}>
            <summary className="btn-main list-none text-base group-open:mb-4 [&::-webkit-details-marker]:hidden">Start an invention</summary>
            <NewProjectForm />
          </details>
          <a className="link w-fit" href="#/assistant">Open engineering assistant</a>
        </div>
        <div className="relative h-72 lg:h-auto">
          {ready && projects && <Suspense fallback={null}><CoreHologram links={links}
            nodes={ready.map((a) => ({ id: a.id, name: a.name, inner: a.discipline === 'Dagsmith Core', state: activity(a.id, projects).state }))} /></Suspense>}
        </div>
      </section>
      <Problem retry={() => { void reload(); void overview.reload(); void events.reload(); void agents.reload(); void tools.reload(); void models.reload(); void providers.reload() }}>{problem}</Problem>
      {(waiting.length > 0 || (projects && o && !problem)) && <Attention items={waiting} />}
      {!projects && !error && <Panel title="Active project"><Loading what="Loading projects" /></Panel>}
      {active && <ActiveProject project={active} agents={agents.data} />}
      <div className="grid items-start gap-4 xl:grid-cols-3">
        <div className="min-w-0 space-y-4">
          {projects && (
            <Panel title="Agents working now">
              <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
                {COUNTED.map((s) => <Badge key={s} tone={count(s) ? TASK[s].tone : 'dim'} open={!count(s)} live={s === 'running' && count(s) > 0}>{s === 'running' ? 'Running' : TASK[s].label} {count(s)}</Badge>)}
                <span className="text-dim">Idle agents: {ready ? `${ready.filter((a) => activity(a.id, projects).state === 'idle').length} of ${ready.length}` : 'Not known'}</span>
              </div>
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
            <Panel title="Recent projects" action={<a className="link" href="#/projects">All projects</a>}>
              {!projects.length && <Empty>No projects yet. Create the first one above.</Empty>}
              <Rows>
                {projects.slice(0, 6).map((p) => (
                  <li key={p.id} className="grid gap-x-4 gap-y-1 py-2 sm:grid-cols-[minmax(0,1fr)_9rem]">
                    <div className="min-w-0"><a className="block truncate font-medium hover:text-accent" href={`#/projects/${p.id}`}>{p.name}</a>
                      {p.lifecycle_type && <p className="text-xs text-dim">{kindOfProject(p)}{p.disciplines?.length ? ` · ${p.disciplines.join(', ')}` : ''}</p>}
                      <p className="truncate text-xs text-dim" title={stage(p)}>{stage(p)}</p></div>
                    <StatusText status={p.status} />
                    {p.tasks.length > 0 && <Progress tasks={p.tasks} label={p.name} />}
                  </li>
                ))}
              </Rows>
            </Panel>
          )}
          <Panel title="System">
            {o ? (
              <Facts rows={[
                ['AI model', o.default_model ?? <a key="m" className="text-warn underline" href="#/settings">Choose a model</a>],
                ['Provider', <a key="p" className="link" href="#/settings">{providers.error || models.error ? 'Status unavailable' : providerStatus}</a>],
                ['Docker executable', docker ? words(docker.status) : 'Not known'],
                ['Tools found', tools.data ? `${tools.data.filter((t) => t.status === 'available').length} of ${tools.data.length}` : tools.error ? 'Not known' : 'Looking…'],
                ['AI requests', o.ai_usage.calls.toLocaleString()],
                ['Tokens in / out', `${o.ai_usage.tokens_in.toLocaleString()} / ${o.ai_usage.tokens_out.toLocaleString()}`],
                ['Known AI cost', (o.ai_usage.cost_usd === null ? 'No prices set' : `$${o.ai_usage.cost_usd.toFixed(4)}`)
                  + (o.ai_usage.cost_usd !== null && o.ai_usage.calls_without_price > 0 ? `, ${o.ai_usage.calls_without_price} requests have no price` : '')],
                ['Free disk space', `${o.system.disk_free_gb} GB`],
                ['Computer', o.system.os],
              ]} />
            ) : !overview.error && <Loading what="Loading system facts" />}
            {o?.default_model && <p className="mt-2 text-xs text-dim">The model is chosen. Dagsmith does not know if it answers until you test it in <a className="link" href="#/settings">Settings</a>.</p>}
            <p className="mt-2 text-xs text-dim">Provider status reflects recorded requests. Docker discovery does not verify a running container.</p>
            <p className="mt-2 text-xs text-dim">Dagsmith does not measure processor, memory, graphics card or temperature.</p>
          </Panel>
        </div>
        <div className="min-w-0 space-y-4">
          {(active || unplanned) && <Panel title="Project actions">
            {unplanned && <p><a className="link" href={`#/projects/${unplanned.id}`}>Continue setup for {unplanned.name}</a> <span className="text-dim">· No plan yet</span></p>}
            {active && <><p className="text-dim">{active.name}</p>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-2">
              <a className="link" href={`#/projects/${active.id}/plan`}>Review project plan</a>
              <a className="link" href={`#/assistant/${active.id}`}>Ask about this project</a>
            </div></>}
          </Panel>}
          {projects && (
            <Panel title="Latest checks">
              <Rows>
                {CHECKS.map(([type, label]) => {
                  const found = results.find((x) => x.r.type === type)
                  return (
                    <li key={type} className="py-2">
                      <p className="flex justify-between gap-3"><span className="font-medium">{label}</span>{!found ? <span className="text-dim">None yet</span>
                        : <a className="link shrink-0" href={`#/workspace/${found.p.id}/${found.r.id}`} aria-label={`Open ${typeName(type)}, version ${found.r.version}`}>Open v{found.r.version}</a>}</p>
                      {found && <><p className="truncate text-xs text-dim">{found.p.name}, {ago(found.r.created_at)}</p>
                        <p className={`text-xs ${found.r.state === 'problems_found' ? 'text-bad' : ''}`}>{PROOF[found.r.state] ?? words(found.r.state)}</p></>}
                    </li>
                  )
                })}
              </Rows>
            </Panel>
          )}
          {projects && (
            <Panel title="Recent results">
              {!results.length && <p className="text-dim">No results yet.</p>}
              <Rows>
                {results.slice(0, 6).map(({ p, r }) => (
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
        <div className="min-w-0 space-y-4">
          <Panel title="Recent activity">{events.data ? <EventList events={events.data} projects={projects} /> : !events.error && <Loading what="Loading activity" />}</Panel>
        </div>
      </div>
    </div>
  )
}
