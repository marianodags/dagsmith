import type { ReactNode } from 'react'
import { call, useLoad, type LogEvent, type Overview, type Project, type Settings } from '../api'
import { Panel, Problem, StatusText, useAction, when } from '../ui'

const ACTIONS: Record<string, string> = {
  'project.create': 'Project created', 'project.update': 'Project changed', 'provider.create': 'AI provider added',
  'provider.update': 'AI provider changed', 'provider.delete': 'AI provider removed', 'model.set': 'Model chosen',
  'model.delete': 'Model removed', 'settings.update': 'Settings saved', 'plan.start': 'Planning started', 'plan.cancel': 'Planning stopped',
  'task.retry': 'Task tried again', 'task.fail': 'Task failed', 'artifact.create': 'Document written',
  'approval.approve': 'You approved', 'approval.reject': 'You rejected', 'tool.run': 'Program run', 'datasheet.read': 'Datasheet read', 'backup.create': 'Backup made', 'knowledge.add': 'Document added', 'knowledge.delete': 'Document deleted',
  'hardware.list': 'Boards listed', 'hardware.request': 'Hardware approval asked', 'hardware.approve': 'You approved hardware work', 'hardware.reject': 'You rejected hardware work',
  'hardware.void': 'Hardware approval voided', 'hardware.start': 'Hardware work started', 'hardware.finish': 'Hardware work ended', 'bench.report': 'Bench result reported by you',
}

export function EventList({ events }: { events: LogEvent[] }) {
  if (!events.length) return <p className="text-dim">Nothing has happened yet.</p>
  return (
    <ul className="divide-y divide-line">
      {events.map((e) => (
        <li key={e.id} className="py-2">
          <div className="flex justify-between gap-3">
            <span className="font-medium">{ACTIONS[e.action] ?? e.action}</span>
            <time className="shrink-0 text-dim" dateTime={e.at}>{when(e.at)}</time>
          </div>
          {e.detail && <p className="break-words text-dim">{e.detail}</p>}
        </li>
      ))}
    </ul>
  )
}

const Row = ({ name, children }: { name: string; children: ReactNode }) => (
  <div className="flex justify-between gap-4 py-1.5"><dt className="text-dim">{name}</dt><dd className="text-right">{children}</dd></div>
)

export function CommandCenter() {
  const overview = useLoad<Overview>('/overview')
  const projects = useLoad<Project[]>('/projects')
  const events = useLoad<LogEvent[]>('/events?limit=8')
  const settings = useLoad<Settings>('/settings')
  const { busy, error, submit } = useAction()
  const o = overview.data

  const create = submit(async (form) => {
    const p = await call<Project>('/projects', 'POST', { name: form.name, description: form.description })
    location.hash = `#/projects/${p.id}`
  })

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">{settings.data?.operator_name ? `Welcome back, ${settings.data.operator_name}` : 'Command center'}</h1>
      <Problem>{overview.error ?? projects.error ?? events.error}</Problem>
      <Panel title="Start an invention">
        <form onSubmit={create} className="space-y-3">
          <label className="block"><span className="mb-1 block font-medium">Project name</span>
            <input name="name" required maxLength={120} placeholder="Gesture robotic arm" /></label>
          <label className="block"><span className="mb-1 block font-medium">What do you want to build?</span>
            <textarea name="description" rows={3} maxLength={20000} placeholder="A small ESP32 robotic arm that follows my hand movements" /></label>
          <Problem>{error}</Problem>
          <button className="btn-main" disabled={busy}>{busy ? 'Creating…' : 'Create project'}</button>
        </form>
      </Panel>
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Recent projects" action={<a className="text-accent hover:underline" href="#/projects">All projects</a>}>
          {projects.data?.length === 0 && <p className="text-dim">No projects yet. Create the first one above.</p>}
          <ul className="divide-y divide-line">
            {projects.data?.slice(0, 5).map((p) => (
              <li key={p.id}><a href={`#/projects/${p.id}`} className="flex justify-between gap-3 py-2 hover:text-accent">
                <span className="truncate">{p.name}</span><StatusText status={p.status} /></a></li>
            ))}
          </ul>
        </Panel>
        <Panel title="System">
          {o && (
            <dl>
              <Row name="AI model">{o.default_model ?? <a className="text-warn underline" href="#/settings">Choose a model</a>}</Row>
              <Row name="AI requests">{o.ai_usage.calls.toLocaleString()}</Row>
              <Row name="Tokens in / out">{o.ai_usage.tokens_in.toLocaleString()} / {o.ai_usage.tokens_out.toLocaleString()}</Row>
              <Row name="Known AI cost">{o.ai_usage.cost_usd === null ? 'No prices set' : `$${o.ai_usage.cost_usd.toFixed(4)}`}
                {o.ai_usage.cost_usd !== null && o.ai_usage.calls_without_price > 0 && `, ${o.ai_usage.calls_without_price} requests have no price`}</Row>
              <Row name="Free disk space">{o.system.disk_free_gb} GB</Row>
              <Row name="Computer">{o.system.os}</Row>
            </dl>
          )}
        </Panel>
      </div>
      <Panel title="Recent activity">{events.data && <EventList events={events.data} />}</Panel>
    </div>
  )
}
