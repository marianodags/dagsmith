import { useId, useState } from 'react'
import { useLoad, type Agent, type Capability, type Disciplines, type ModelConfig, type ProjectWork } from '../api'
import { Abilities } from '../components/Abilities'
import { Table } from '../components/Table'
import { AgentIcon, familyColor, Meter } from '../components/Family'
import { Icon } from '../components/Icon'
import { took, WorkflowPanel } from '../components/WorkflowPanel'
import { ago, Badge, Empty, Facts, Loading, Page, Panel, Problem, typeName, words, type Tone } from '../ui'
import { useWork } from '../work'

const STATE = {
  working: { label: 'Working', tone: 'accent' }, waiting: { label: 'Waiting', tone: 'warn' }, failed: { label: 'Last run failed', tone: 'bad' }, idle: { label: 'Idle', tone: 'dim' },
} satisfies Record<string, { label: string; tone: Tone }>
type State = keyof typeof STATE

/** What one agent does now, from the latest plan of every active project. */
export function activity(id: string, projects: ProjectWork[]) {
  const tasks = projects.flatMap((project) => project.tasks.filter((t) => t.agent === id).map((task) => ({ task, project })))
  const results = projects.flatMap((project) => project.results.filter((r) => r.author === id).map((result) => ({ result, project })))
  const ran = tasks.filter(({ task }) => task.started_at && task.finished_at).sort((a, b) => Date.parse(b.task.finished_at!) - Date.parse(a.task.finished_at!))
  const working = tasks.find(({ task }) => task.status === 'running')
  const waiting = tasks.find(({ task }) => task.status === 'pending') ?? tasks.find(({ task }) => task.status === 'blocked')
  const failed = ran[0]?.task.status === 'failed' ? ran[0] : undefined
  const state: State = working ? 'working' : waiting ? 'waiting' : failed ? 'failed' : 'idle'
  return { state, now: working ?? waiting ?? failed, last: ran[0]?.task.finished_at, newest: results.sort((a, b) => Date.parse(b.result.created_at) - Date.parse(a.result.created_at))[0] }
}

/** "2 of 6: Analytical calculations" */
const levelText = (level: number, levels: string[]) => level ? `${level} of ${levels.length - 1}: ${levels[level] ?? 'Not known'}` : 'Planned'

/** The programs this agent can start. Asked only when a row with programs opens, because looking for them takes time. */
function Programs({ ids }: { ids: string[] }) {
  const { data, error } = useLoad<Capability[]>('/capabilities')
  return (
    <ul className="space-y-1">
      {ids.map((id) => {
        const c = data?.find((x) => x.id === id)
        return <li key={id}>{c?.name ?? id}: {c ? <Badge tone={c.status === 'available' ? 'good' : c.status === 'missing' ? 'warn' : 'bad'} open={c.status === 'missing'}>{c.status === 'available' ? 'Available' : c.status === 'missing' ? 'Missing' : 'Found, but not working'}</Badge> : data || error ? 'Not known' : 'Looking…'}</li>
      })}
    </ul>
  )
}

function Details({ a, disciplines, projects }: { a: Agent; disciplines?: Disciplines; projects?: ProjectWork[] }) {
  const models = useLoad<ModelConfig[]>('/models')
  const own = models.data?.find((m) => m.role === a.id), model = own ?? models.data?.find((m) => m.role === 'default')
  const home = disciplines?.disciplines.find((d) => d.agents.includes(a.id))
  const names = (types: string[]) => types.map(typeName).join(', ') || 'Nothing'
  const failed = projects?.flatMap((p) => p.tasks.filter((t) => t.agent === a.id && t.status === 'failed').map((t) => ({ p, t })))
  return (
    <div className="grid gap-x-8 rounded-md border border-line bg-ink/40 px-3 py-1 md:grid-cols-2">
      <Facts rows={[
        ['Needs', names(a.inputs)],
        ['Also uses', names(a.uses)],
        ['Delivers', typeName(a.output)],
        ['Needs your approval', a.gate ? 'Yes, before other agents build on it' : 'No'],
        ['Programs', a.tools.length ? <Programs ids={a.tools} /> : 'None'],
      ]} />
      <Facts rows={[
        ['AI model', !a.asks_ai ? 'Fixed rules, no AI model' : model ? <><span className="break-all font-mono text-xs">{model.model}</span>, {own ? 'chosen for this agent' : 'the default model'}</> : models.data ? 'No model is chosen' : models.error ? 'Not known' : 'Looking…'],
        ['Level', a.level === null ? 'None of its own: it plans, writes or checks' : disciplines ? levelText(a.level, disciplines.levels) : 'Not known'],
        ['Does not do', home?.limit || (disciplines ? 'Not written down' : 'Not known')],
        ['Errors in the latest plans', !failed ? 'Not known' : !failed.length ? 'None' : (
          <ul className="space-y-1">{failed.map(({ p, t }) => <li key={t.id}><a className="link" href={`#/projects/${p.id}/plan`}>{p.name}</a>: <span className="text-bad">{t.note || 'It failed without a reason'}</span></li>)}</ul>)],
      ]} />
    </div>
  )
}

function Card({ a, projects, open, toggle, disciplines }: { a: Agent; projects?: ProjectWork[]; open: boolean; toggle: () => void; disciplines?: Disciplines }) {
  const id = useId()
  const { state, now, last, newest } = activity(a.id, projects ?? [])
  const color = familyColor(a.id)
  return (
    <li className={`card flex min-w-0 flex-col gap-2.5 ${open ? 'col-span-full' : ''}`} style={state === 'working' ? { borderColor: 'var(--color-ember)' } : undefined}>
      <div className="flex items-start gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-md border" style={{ borderColor: `color-mix(in srgb, ${color} 45%, transparent)`, background: `color-mix(in srgb, ${color} 12%, transparent)` }}><AgentIcon agent={a.id} className="size-5" /></span>
        <div className="min-w-0 flex-1"><h3 className="font-display text-base leading-snug font-semibold">{a.name}</h3><p className="text-xs" style={{ color }}>{a.discipline}</p></div>
        {projects ? <Badge tone={STATE[state].tone} live={state === 'working'} open={state === 'idle' || state === 'waiting'}>{STATE[state].label}</Badge> : <span className="text-dim">Not known</span>}
      </div>
      <p className={`text-dim ${open ? '' : 'line-clamp-2'}`} title={open ? undefined : a.role}>{a.role}</p>
      {now && <p className="break-words">{now.task.title} <a className="link text-xs" href={`#/projects/${now.project.id}/plan`}>{now.project.name}</a>{now.task.note && <span className="block text-xs text-dim">{now.task.note}</span>}</p>}
      {newest && <p className="truncate"><a className="link" href={`#/workspace/${newest.project.id}/${newest.result.id}`}>{typeName(newest.result.type)}, version {newest.result.version}</a> <span className="text-xs text-dim">{words(newest.result.state)}</span></p>}
      <div className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t border-line/60 pt-2 text-xs text-dim">
        <span>{state === 'working' ? `Runs for ${took(now!.task)}` : last ? ago(last) : projects && 'No run yet'}</span>
        {a.level !== null && <span className="inline-flex items-center gap-1.5"><Meter level={a.level} />Level {a.level}</span>}
        <button type="button" className="inline-flex items-center gap-1 text-text hover:text-accent" aria-label={`Details of ${a.name}`} aria-expanded={open} aria-controls={open ? id : undefined} onClick={toggle}>Details<Icon name="right" className={`size-3 transition-transform ${open ? 'rotate-90' : ''}`} /></button>
      </div>
      {open && <div id={id}><Details a={a} disciplines={disciplines} projects={projects} /></div>}
    </li>
  )
}

export function AgentCenter() {
  const { data, error, reload } = useLoad<Agent[]>('/agents')
  const disciplines = useLoad<Disciplines>('/disciplines')
  const work = useWork()
  const [open, setOpen] = useState('')
  const [text, setText] = useState('')
  const [state, setState] = useState('')
  const ready = data?.filter((a) => a.ready), planned = data?.filter((a) => !a.ready) ?? []
  const states = new Map(ready?.map((a) => [a.id, activity(a.id, work.projects ?? []).state]))
  const shown = ready?.filter((a) => (!state || states.get(a.id) === state) && `${a.name} ${a.discipline} ${a.role}`.toLowerCase().includes(text.trim().toLowerCase())) ?? []
  return (
    <Page art="agents" title="Agents" about="Who works on what, from the latest plan of every active project.">
      <Problem retry={reload}>{error}</Problem>
      <Problem retry={work.reload}>{work.error}</Problem>
      <WorkflowPanel agents={data} />
      <Panel title={`Ready to work · ${shown.length} of ${ready?.length ?? 0}`} action={
        <div role="search" aria-label="Filter agents" className="flex min-w-0 flex-wrap items-center gap-2">
          <input type="search" aria-label="Search agents" placeholder="Name, discipline or role" className="w-full py-1 sm:w-56" value={text} onChange={(e) => setText(e.target.value)} />
          <select aria-label="State" className="w-full py-1 sm:w-auto" value={state} disabled={!work.projects} onChange={(e) => setState(e.target.value)}>
            <option value="">Every state ({ready?.length ?? 0})</option>
            {Object.entries(STATE).map(([k, s]) => <option key={k} value={k}>{s.label} ({[...states.values()].filter((x) => x === k).length})</option>)}
          </select>
        </div>}>
        {!data && !error && <Loading what="Loading agents" lines={6} />}
        {data && !shown.length && <Empty>{ready?.length ? 'No agent fits this search.' : 'No agent is ready.'}</Empty>}
        {shown.length > 0 && (
          <ul aria-label="Agents" className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,18rem),1fr))] gap-3">
            {shown.map((a) => <Card key={a.id} a={a} projects={work.projects} open={a.id === open} toggle={() => setOpen(a.id === open ? '' : a.id)} disciplines={disciplines.data} />)}
          </ul>
        )}
      </Panel>
      <Abilities agents={data} />
      <Panel title="Disciplines">
        <p className="mb-2 text-dim">How far each discipline really is. Only the last level means tested on the real thing.</p>
        <Problem retry={() => void disciplines.reload()}>{disciplines.error}</Problem>
        {!disciplines.data && !disciplines.error && <Loading what="Loading disciplines" />}
        {disciplines.data && !disciplines.data.disciplines.length && <Empty>No discipline is listed.</Empty>}
        {!!disciplines.data?.disciplines.length && <Table caption="" head={['Discipline', 'Level', 'Proof', 'What is missing']} rows={disciplines.data.disciplines.map((d) => [
          d.name, d.level ? <><Meter level={d.level} /><span className="block">{levelText(d.level, disciplines.data!.levels)}</span></> : <Badge tone="dim" open>Planned</Badge>, d.proof || 'None yet', d.limit || 'Not written down'])} />}
      </Panel>
      {planned.length > 0 && (
        <Panel title="Planned, not built yet">
          <ul className="divide-y divide-line/60">
            {planned.map((a) => <li key={a.id} className="flex justify-between gap-4 py-1.5"><p className="min-w-0"><span className="font-medium">{a.name}</span> <span className="text-dim">{a.role}</span></p><span className="shrink-0 text-dim">Phase {a.phase}</span></li>)}
          </ul>
        </Panel>
      )}
    </Page>
  )
}
