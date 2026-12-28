import { useState } from 'react'
import { useLoad, type Agent, type ProjectWork } from '../api'
import { took, WorkflowPanel } from '../components/WorkflowPanel'
import { ago, Badge, Empty, Loading, Page, Panel, Problem, typeName, words, type Tone } from '../ui'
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

function Row({ a, first, projects }: { a: Agent; first: number; projects?: ProjectWork[] }) {
  const { state, now, last, newest } = activity(a.id, projects ?? [])
  return (
    <tr className="align-top">
      {first > 0 && <th scope="rowgroup" rowSpan={first} className="label py-1 pr-3 leading-5">{a.discipline}</th>}
      <th scope="row" className="max-w-0 py-1 pr-3 font-normal"><p className="truncate" title={a.role}><span className="font-medium">{a.name}</span> <span className="text-xs text-dim">{a.role}</span></p></th>
      <td className="py-1 pr-3">{projects ? <Badge tone={STATE[state].tone} live={state === 'working'} open={state === 'idle' || state === 'waiting'}>{STATE[state].label}</Badge> : 'Not known'}</td>
      <td className="max-w-0 py-1 pr-3">{now && (
        <p className="truncate" title={[now.task.title, now.project.name, now.task.note].filter(Boolean).join('. ')}>{now.task.title} <a className="link text-xs" href={`#/projects/${now.project.id}/plan`}>{now.project.name}</a>
          {now.task.note && <span className="text-xs text-dim"> {now.task.note}</span>}</p>)}</td>
      <td className="whitespace-nowrap py-1 pr-3 text-xs leading-5 text-dim">{state === 'working' ? `Runs for ${took(now!.task)}` : last ? ago(last) : projects && 'None yet'}</td>
      <td className="max-w-0 py-1">{newest && (
        <p className="truncate"><a className="link" href={`#/workspace/${newest.project.id}/${newest.result.id}`}>{typeName(newest.result.type)}, version {newest.result.version}</a> <span className="text-xs text-dim">{words(newest.result.state)}</span></p>)}</td>
    </tr>
  )
}

export function AgentCenter() {
  const { data, error, reload } = useLoad<Agent[]>('/agents')
  const work = useWork()
  const [text, setText] = useState('')
  const [state, setState] = useState('')
  const ready = data?.filter((a) => a.ready), planned = data?.filter((a) => !a.ready) ?? []
  const states = new Map(ready?.map((a) => [a.id, activity(a.id, work.projects ?? []).state]))
  const shown = ready?.filter((a) => (!state || states.get(a.id) === state) && `${a.name} ${a.discipline} ${a.role}`.toLowerCase().includes(text.trim().toLowerCase())) ?? []
  const groups = [...new Set(shown.map((a) => a.discipline))].map((d) => [d, shown.filter((a) => a.discipline === d)] as const)
  return (
    <Page title="Agents" about="Who works on what, from the latest plan of every active project.">
      <Problem retry={reload}>{error}</Problem>
      <Problem retry={work.reload}>{work.error}</Problem>
      <WorkflowPanel agents={data} />
      <Panel title="Ready to work" action={
        <div className="flex flex-wrap items-center gap-2">
          <input type="search" aria-label="Search agents" placeholder="Name, discipline or role" className="w-56 py-1" value={text} onChange={(e) => setText(e.target.value)} />
          <select aria-label="State" className="w-auto py-1" value={state} disabled={!work.projects} onChange={(e) => setState(e.target.value)}>
            <option value="">Every state ({ready?.length ?? 0})</option>
            {Object.entries(STATE).map(([k, s]) => <option key={k} value={k}>{s.label} ({[...states.values()].filter((x) => x === k).length})</option>)}
          </select>
        </div>}>
        {!data && !error && <Loading what="Loading agents" lines={6} />}
        {data && !shown.length && <Empty>{ready?.length ? 'No agent fits this search.' : 'No agent is ready.'}</Empty>}
        {shown.length > 0 && (
          <div className="overflow-x-auto" role="group" aria-label="Agents table" tabIndex={0}>
            <table className="w-full min-w-[62rem] table-fixed text-left">
              <thead className="label"><tr>
                {[['Discipline', 'w-28'], ['Agent', 'w-[23%]'], ['State', 'w-36'], ['Task and project', 'w-[22%]'], ['Last activity', 'w-36'], ['Newest result', '']].map(([h, w]) => <th key={h} scope="col" className={`pb-1.5 pr-3 font-medium ${w}`}>{h}</th>)}
              </tr></thead>
              {groups.map(([discipline, agents]) => (
                <tbody key={discipline} className="border-t border-line/60">{agents.map((a, i) => <Row key={a.id} a={a} first={i ? 0 : agents.length} projects={work.projects} />)}</tbody>
              ))}
            </table>
          </div>
        )}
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
