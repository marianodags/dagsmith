import { useState } from 'react'
import { useLoad, type Agent, type Registry } from '../api'
import { Badge, Empty, Loading, Panel, Problem, typeName } from '../ui'
import { AgentIcon, familyColor } from './Family'

/** Six steps, filled up to the level that tests show. The last one needs a real machine. */
function Steps({ level, levels }: { level: number; levels: string[] }) {
  return (
    <span className="flex items-center gap-2 text-xs">
      <span aria-hidden className="flex gap-0.5">{levels.slice(1).map((name, i) => <span key={name} title={name} className={`h-1.5 w-4 rounded-full ${i < level ? 'bg-accent' : 'bg-line'}`} />)}</span>
      <span className="text-dim">{level} of {levels.length - 1}: {levels[level]}</span>
    </span>
  )
}

/** What each agent can do, by the list that the planner and the queue use themselves. */
export function Abilities({ agents }: { agents?: Agent[] }) {
  const { data, error, reload } = useLoad<Registry>('/registry')
  const [text, setText] = useState('')
  const name = (id: string) => agents?.find((a) => a.id === id)?.name ?? id
  const wanted = text.trim().toLowerCase()
  const shown = data?.skills.filter((s) => `${s.name} ${name(s.agent)} ${s.operations.join(' ')} ${s.limits}`.toLowerCase().includes(wanted)) ?? []
  return (
    <Panel title="What Dagsmith can do" action={<input type="search" aria-label="Search abilities" placeholder="Fuse, camera, firmware…" className="w-56 py-1" value={text} onChange={(e) => setText(e.target.value)} />}>
      <p className="mb-3 text-dim">The planner gives out work by this list. Work that nothing here covers is blocked before it starts, and named below.</p>
      <Problem retry={reload}>{error}</Problem>
      {!data && !error && <Loading what="Loading abilities" lines={5} />}
      {!!data?.gaps.length && (
        <section aria-label="Missing abilities" className="mb-4 rounded-md border border-warn/50 bg-warn/5 p-3">
          <h3 className="font-medium text-warn">Needs new code in Dagsmith</h3>
          <ul className="mt-1 space-y-2">{data.gaps.map((g) => (
            <li key={`${g.project_id}${g.task}`}><a className="link" href={`#/projects/${g.project_id}/plan`}>{g.project}, {g.task}</a>: {g.ability}. <span className="text-dim">{g.otherwise}.</span></li>))}</ul>
        </section>
      )}
      {data && !shown.length && <Empty>Nothing on the list fits this search.</Empty>}
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,20rem),1fr))] gap-3">
        {shown.map((s) => (
          <li key={s.id} className="flex flex-col gap-1.5 rounded-md border border-line bg-ink/40 p-3" style={{ borderLeft: `3px solid ${familyColor(s.agent)}` }}>
            <div className="flex items-center gap-2"><span style={{ color: familyColor(s.agent) }}><AgentIcon agent={s.agent} className="size-5" /></span><h3 className="font-medium">{s.name}</h3></div>
            <p className="text-xs text-dim">{name(s.agent)} makes: {typeName(s.output)}</p>
            <p className="flex flex-wrap gap-1">{s.operations.map((o) => <span key={o} className="rounded bg-raised px-1.5 py-0.5 text-xs">{o}</span>)}</p>
            {s.machines.length > 0 && <p className="text-xs"><Badge tone="warn" open>Only for</Badge> {s.machines.map((m) => data!.machines[m]).join(' and ')}</p>}
            <p className="text-xs"><span className="text-dim">Checked by:</span> {s.validated_by}</p>
            <p className="text-xs"><span className="text-dim">Limits:</span> {s.limits}</p>
            <div className="mt-auto pt-1"><Steps level={s.maturity} levels={data!.levels} /></div>
          </li>
        ))}
      </ul>
    </Panel>
  )
}
