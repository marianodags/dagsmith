import { RANK, tally } from '../components/Proof'
import { FoldedList, Table } from '../components/Table'
import { Badge, List, words, type Tone } from '../ui'

type Verdict = 'pass' | 'warn' | 'fail'
type Quantity = { label: string; value: number | null; unit: string }
const BASIS = { stated: 'Your words', circuit: 'Circuit', design: 'Design', maker: 'Maker’s page', assumed: 'Assumed' }
export type Calculation = {
  calculations: {
    id: string; name: string; about: string; formula: string; verdict: Verdict
    assumes?: string; limits?: string // missing in results made before 2026-12-30
    inputs: { name: string; label: string; value: number; unit: string; basis: keyof typeof BASIS; source: string }[]
    results: Quantity[]
    checks: { value: string; rule: string; limit: string; is: number; limit_is: number; unit: string; margin_percent: number | null; verdict: Verdict }[]
    sensitivity: { moved_percent: number; flips: boolean; alone: string[]; not_moved: string[]; text: string }
    simulation?: { tool: string; version: string; status: 'ran' | 'failed' | 'not_run'; meshes: { bricks: string; deflection_mm: number }[]; text: string }
  }[]
  assumptions: string[]; warnings: string[]; not_covered: string[]; open_questions: string[]
}
export type Procurement = {
  items: { name: string; refs: string[]; needed: number; spares: number; spares_why: string; buy: number; pages: string[]; note: string; price: string; stock: string }[]
  warnings: string[]
  shortlist?: { job: string; name: string; needs_review: boolean; options: { part: string; page: string; component_id: string; verdict: 'fits' | 'missing_data' | 'rejected'; reason: string; status: string }[] }[]
}
const VERDICT = { fits: ['Fits on paper', 'good'], missing_data: ['Numbers missing', 'warn'], rejected: ['Does not fit', 'bad'] } as const
export type Diagnosis = {
  log: { lines: number; readings: number; starts: number; raw: [number, number] | null; states: Record<string, number> } | null
  causes: { rank: number; id: string; cause: string; strength: string; evidence: string[]; next: string; tells: string }[]
  opinions: { cause: string; why: string; next_check: string }[]
  opinion_note: string; warnings: string[]
}

const MARK: Record<Verdict, [string, Tone]> = { pass: ['OK on paper', 'good'], warn: ['Small margin', 'warn'], fail: ['Problem', 'bad'] }

/** Where a number comes from. A web address in it can be opened. */
const Source = ({ text }: { text: string }) => (
  <span className="text-dim">{text.split(/(https:\/\/\S+)/).map((x, i) => i % 2 ? <a key={i} href={x} target="_blank" rel="noreferrer" className="link break-all">{x}</a> : x)}</span>
)

export const CalculationView = ({ c }: { c: Calculation }) => (
  <div className="space-y-6">
    <List title="Warnings" tone="text-warn" items={c.warnings} />
    {c.calculations.map((d, i) => (
      <section key={i} className="space-y-3 border-t border-line pt-4">
        <h3 className="font-semibold">{d.name}: {d.about} <Badge tone={MARK[d.verdict][1]}>{MARK[d.verdict][0]}</Badge></h3>
        <p className="code break-words">{d.formula}</p>
        {d.assumes && <p><b>Takes for granted:</b> {d.assumes}.</p>}
        {d.limits && <p className="text-warn"><b>Limits of this formula:</b> {d.limits}.</p>}
        <Table caption="Result" head={['Quantity', 'Value']} rows={d.results.map((r) => [r.label, <b>{r.value === null ? 'no solution' : `${r.value} ${r.unit}`}</b>])} />
        <Table caption={`Checks: ${tally(d.checks.map((k) => k.verdict))}`} head={['Result', 'Value', 'Is', 'Limit', 'Margin']} rows={[...d.checks].sort((a, b) => RANK[a.verdict] - RANK[b.verdict]).map((k) => [
          <Badge tone={MARK[k.verdict][1]}>{MARK[k.verdict][0]}</Badge>, k.value, `${k.is} ${k.unit}`, `${words(k.limit)}: ${k.rule} ${k.limit_is} ${k.unit}`, k.margin_percent === null ? '' : `${k.margin_percent}%`])} />
        <Table caption="Inputs" head={['Input', 'Value', 'Basis', 'From']} rows={d.inputs.map((x) => [
          x.label, `${x.value} ${x.unit}`, <span className={x.basis === 'assumed' ? 'text-warn' : ''}>{BASIS[x.basis]}</span>, <Source text={x.source} />])} />
        {d.simulation && (
          <div className="space-y-2 rounded-md border border-line bg-ink/40 px-3 py-2">
            <p><b>Second way, with {d.simulation.tool} {d.simulation.version}:</b> <Badge tone={d.simulation.status === 'ran' ? 'accent' : 'warn'} open={d.simulation.status !== 'ran'}>{{ ran: 'Simulated', failed: 'Failed', not_run: 'Not run' }[d.simulation.status]}</Badge></p>
            <p className="break-words">{d.simulation.text}.</p>
            {d.simulation.meshes.length > 0 && <Table caption="" head={['Bricks', 'Bend at the end']} rows={d.simulation.meshes.map((m) => [m.bricks, `${m.deflection_mm} mm`])} />}
          </div>
        )}
        <p className={d.sensitivity.flips ? 'font-medium text-warn' : 'text-dim'}>
          {d.sensitivity.text}.{d.sensitivity.not_moved.length > 0 && ` Could not be moved: ${d.sensitivity.not_moved.join(', ')}.`}
        </p>
      </section>
    ))}
    <List title="Assumptions to check" tone="text-warn" items={c.assumptions} />
    <List title="Not answered" tone="text-warn" items={c.open_questions} />
    <List title="Not covered" tone="text-warn" items={c.not_covered} />
  </div>
)

export const ProcurementView = ({ c }: { c: Procurement }) => (
  <div className="space-y-4">
    <List title="Before you order" tone="text-warn" items={c.warnings} />
    <Table caption="Parts to get" head={['Reference', 'Part', 'Source', 'Needed', 'Spares', 'Buy', 'Price', 'Stock']} rows={c.items.map((x) => [
      <span className="font-mono text-xs">{x.refs.join(', ')}</span>,
      <><b>{x.name}</b> <span className="block text-dim">{x.note}</span></>,
      x.pages.length ? x.pages.map((p) => <a key={p} href={p} target="_blank" rel="noreferrer" className="link block min-w-40 break-all">{p}</a>) : <span className="text-dim">None recorded</span>,
      x.needed, <>{x.spares}{x.spares_why && <span className="text-dim"> {x.spares_why}</span>}</>, x.buy, <span className="text-dim">{x.price}</span>, <span className="text-dim">{x.stock}</span>])} />
    {c.shortlist && (
      <section aria-label="Choices for each job" className="space-y-2">
        <h3 className="font-semibold">Choices for each job</h3>
        <p className="text-dim">Compared by rule, with numbers from the makers' own pages. All numbers and your review are on the <a className="link" href="#/components">Components page</a>.</p>
        {c.shortlist.map((s) => (
          <details key={s.job} className="rounded-md border border-line p-2">
            <summary className="cursor-pointer"><b>{s.name}</b> <span className="text-dim">{s.job}. {s.options.filter((o) => o.verdict !== 'rejected').length} of {s.options.length} possible</span>{s.needs_review && <span className="text-warn"> Safety part: needs your review</span>}</summary>
            <ul className="mt-2 space-y-2">{s.options.map((o) => (
              <li key={o.component_id}><Badge tone={VERDICT[o.verdict][1]}>{VERDICT[o.verdict][0]}</Badge> <a className="link" href={o.page} target="_blank" rel="noreferrer">{o.part}</a> <span className="text-dim">{o.reason}</span></li>))}</ul>
          </details>))}
      </section>)}
  </div>
)

export const DiagnosisView = ({ c }: { c: Diagnosis }) => (
  <div className="space-y-4">
    <List title="Read this first" tone="text-warn" items={c.warnings} />
    {c.causes.length > 0 && (
      <ol className="space-y-4">
        {c.causes.map((x) => (
          <li key={x.id} className="space-y-2 border-t border-line pt-3">
            <h3 className="font-semibold">{x.rank}. {x.cause} <span className="font-normal text-dim">({x.strength})</span></h3>
            <FoldedList title="Evidence" items={x.evidence} />
            <p><b>Measure next:</b> {x.next}.</p>
            <p><b>What it tells you:</b> {x.tells}.</p>
          </li>
        ))}
      </ol>
    )}
    <List title="Other ideas, in the AI model's opinion" items={c.opinions.map((o) => <><b>{o.cause}</b> {o.why} <span className="text-dim">Check: {o.next_check}</span></>)} />
    {c.opinion_note && <p className="text-dim">{c.opinion_note}</p>}
    {c.log && <p className="text-dim">Serial log: {c.log.lines} lines, {c.log.readings} readings, {c.log.starts} board starts{c.log.raw && `, raw ${c.log.raw[0]} to ${c.log.raw[1]}`}.</p>}
  </div>
)
