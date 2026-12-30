import { useState, type ReactNode } from 'react'
import { call, useLoad } from '../../api'
import { Badge, Empty, Facts, Field, List, Loading, Panel, Problem, useAction, when, words } from '../../ui'
import { Copyable } from '../Table'
import type { Advice, Choice, Registry, Tool } from './types'

const GROUPS: [string, string][] = [['spice', 'Circuit simulators (SPICE)'], ['power', 'Power electronics'], ['eda', 'Schematic and board design'], ['interactive', 'Interactive and teaching simulators']]
const TOY = 'Not a professional validation tool'
/** The step where a sample simulation has passed. Below it nothing was run here. */
const PROVEN = 6

const State = ({ n, states }: { n: number; states: string[] }) => <Badge tone={n >= PROVEN ? 'accent' : 'dim'} open={n < PROVEN}><span className="whitespace-normal">{n} of {states.length || 8}: {states[n - 1] ?? 'State not known'}</span></Badge>
const said = (x: unknown): ReactNode => (Array.isArray(x) ? x.join(', ') : typeof x === 'boolean' ? (x ? 'Yes' : 'No') : typeof x === 'string' || typeof x === 'number' ? x : '') || <span className="text-dim">Not recorded</span>

function Row({ t, states }: { t: Tool; states: string[] }) {
  return (
    <li>
      <details className="py-2">
        <summary className="rounded px-1 hover:bg-raised/60">
          <span className="font-medium">{t.name}</span> <span className="text-dim">{t.vendor}</span>
          <span className="block pl-4"><State n={t.state} states={states} /></span>
          {t.group === 'interactive' && <span className="block pl-4 text-warn">{TOY}</span>}
        </summary>
        <div className="mt-2 space-y-4 pl-4">
          <p className="break-words"><b>Proof:</b> {t.state_proof || 'No proof is recorded.'}</p>
          {t.last_check && <p className="break-words">Last check {when(t.last_check.at)}: <Badge tone={t.last_check.ok ? 'accent' : 'bad'}>{t.last_check.ok ? 'Passed' : 'Failed'}</Badge> {t.last_check.detail}</p>}
          <List title="Limits" tone="text-warn" items={t.limitations ?? []} />
          <Facts rows={[
            ['Used for', said(t.scope)], ['Version', said(t.version)], ['Place on this PC', t.path ? <Copyable text={t.path} what="path" /> : said('')], ['License', said(t.license)], ['Commercial use', said(t.commercial_use)],
            ['Systems', said(t.os)], ['Analyses', said(t.analyses)], ['SPICE dialects', said(t.dialects)], ['Part models', said(t.models)], ['Netlist', said(t.netlist)], ['Reads', said(t.formats_in)], ['Writes', said(t.formats_out)],
            ['Result files', said(t.result_formats)], ['Automation', said(t.automation)], ['Command line', said(t.cli)], ['Through its window', said(t.gui_automation)], ['Order of work', said(t.priority)],
          ]} />
          <div><h4 className="font-semibold">How to get it</h4><p className="break-words">{said(t.install)}</p></div>
          <List title="Sources" items={(t.sources ?? []).map((s) => <><a className="link" href={/^https?:/.test(s.url) ? s.url : undefined} target="_blank" rel="noreferrer">{s.url}</a> {s.what}</>)} />
          {t.checked_on && <p className="text-xs text-dim">Facts read from these sources on {t.checked_on}.</p>}
        </div>
      </details>
    </li>
  )
}

export function Tools() {
  const { data, error, reload } = useLoad<Registry>('/electronics/tools')
  if (!data) return error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the tools" lines={6} />
  const states = data.states ?? [], tools = [...(data.tools ?? [])].sort((a, b) => b.state - a.state || a.priority - b.priority || a.name.localeCompare(b.name))
  const groups = [...GROUPS, ...[...new Set(tools.map((t) => t.group as string))].filter((g) => !GROUPS.some(([id]) => id === g)).map((g): [string, string] => [g, words(g)])]
  return (
    <div className="space-y-5">
      <Problem retry={reload}>{error}</Problem>
      <p className="text-dim">Each tool has a state from 1 to {states.length}, with its proof. A tool that is only listed here cannot be started from Dagsmith.</p>
      <details><summary className="font-semibold">What the states mean</summary><ol className="mt-1 list-decimal space-y-1 pl-6">{states.map((s) => <li key={s}>{s}</li>)}</ol></details>
      {!tools.length && <Empty>No tool is registered.</Empty>}
      <div className="grid items-start gap-5 xl:grid-cols-2">
        {groups.map(([id, title]) => {
          const mine = tools.filter((t) => t.group === id)
          return mine.length > 0 && <Panel key={id} title={title}>{id === 'interactive' && <p className="mb-2 text-warn">For learning and quick tries. {TOY}.</p>}<ul className="divide-y divide-line">{mine.map((t) => <Row key={t.id} t={t} states={states} />)}</ul></Panel>
        })}
      </div>
    </div>
  )
}

export const TASKS: [string, string][] = [
  ['analog', 'Analog circuit'], ['mixed', 'Analog and digital together'], ['switching', 'Switching power supply'], ['pcb', 'Schematic and circuit board'], ['cosim', 'Microcontroller firmware with its circuit'],
  ['mcu_basic', 'Simple microcontroller trial'], ['interactive', 'Learn or show how a circuit works'], ['rf', 'Radio frequency'], ['ti_models', 'Parts with Texas Instruments models'], ['microcap', 'Old Micro-Cap files'], ['browser', 'Works in the browser'],
]
const ANALYSES: [string, string][] = [['op', 'Operating point'], ['dc', 'DC sweep'], ['tran', 'Over time'], ['ac', 'Over frequency'], ['noise', 'Noise']]

function Advised({ c, states, mine }: { c: Choice; states: string[]; mine: boolean }) {
  return (
    <li className="space-y-2 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4"><h3 className="font-semibold">{c.name}{mine && <span className="font-normal text-dim">, your choice</span>}</h3><Badge tone={c.usable_now ? 'accent' : 'warn'} open={!c.usable_now}>{c.usable_now ? 'Usable now' : 'Not usable now'}</Badge></div>
      <State n={c.state} states={states} />
      <List title="Why" items={c.reasons ?? []} />
      <List title="Take care" tone="text-warn" items={c.cautions ?? []} />
      {c.usable_now && c.tool === 'ngspice' && <a className="btn" href="#/electronics/simulate">Simulate with it</a>}
    </li>
  )
}

export function Choose() {
  const registry = useLoad<Registry>('/electronics/tools')
  const [task, setTask] = useState('analog')
  const [analyses, setAnalyses] = useState<string[]>([])
  const [advice, setAdvice] = useState<Advice & { wanted: string }>()
  const { busy, error, submit } = useAction()
  const ask = submit(async (f) => {
    setAdvice(undefined)
    const answer = await call<Advice>('/electronics/recommend', 'POST', {
      task, analyses, formats: f.formats.split(/[\s,]+/).filter(Boolean), mcu: f.mcu.trim(), ...(f.simulator && { simulator: f.simulator }),
    })
    setAdvice({ ...answer, wanted: f.simulator })
  })
  const states = registry.data?.states ?? []
  return (
    <div className="grid items-start gap-5 xl:grid-cols-2">
      <Panel title="What do you want to do?">
        <form onSubmit={ask} className="space-y-4">
          <Field label="Task"><select value={task} onChange={(e) => setTask(e.target.value)}>{TASKS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></Field>
          <fieldset><legend className="mb-1 font-medium">Analyses you need (optional)</legend><div className="flex flex-wrap gap-x-4 gap-y-1">{ANALYSES.map(([id, label]) => (
            <label key={id} className="inline-flex items-center gap-2"><input type="checkbox" checked={analyses.includes(id)} onChange={(e) => setAnalyses(e.target.checked ? [...analyses, id] : analyses.filter((a) => a !== id))} />{label}</label>
          ))}</div></fieldset>
          <Field label="File types you need (optional)" hint="Put a comma between them, for example .cir, .asc"><input name="formats" /></Field>
          <Field label="Microcontroller (optional)"><input name="mcu" placeholder="ESP32" /></Field>
          <Field label="Your own choice (optional)" hint="Dagsmith checks it for this task. It does not replace it."><select name="simulator"><option value="">Let Dagsmith suggest</option>{registry.data?.tools?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select></Field>
          <Problem retry={registry.reload}>{registry.error && `The list of tools did not load: ${registry.error}`}</Problem>
          <Problem>{error}</Problem>
          <button className="btn-main" disabled={busy}>{busy ? 'Looking…' : 'Suggest a tool'}</button>
        </form>
      </Panel>
      <Panel title="Suggestion">
        <div aria-live="polite">
          {busy ? <Loading what="Looking for a tool" /> : !advice ? <Empty>Describe the task, and the suggestion appears here with its reasons.</Empty> : (
            <>
              {advice.choices?.length ? <ul className="divide-y divide-line">{advice.choices.map((c) => <Advised key={c.tool} c={c} states={states} mine={c.tool === advice.wanted} />)}</ul> : <p>No tool in the registry fits this task.</p>}
              {advice.alternative && <p className="mt-3 break-words"><b>Another way:</b> {registry.data?.tools?.find((t) => t.id === advice.alternative)?.name ?? advice.alternative}</p>}
              <p className="mt-3 text-dim">This is advice. You decide which tool to use.</p>
            </>
          )}
        </div>
      </Panel>
    </div>
  )
}
