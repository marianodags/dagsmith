import { List, words } from '../ui'

type Verdict = 'pass' | 'warn' | 'fail'
type Quantity = { label: string; value: number | null; unit: string }
export type Calculation = {
  calculations: {
    id: string; name: string; about: string; formula: string; verdict: Verdict
    inputs: { name: string; label: string; value: number; unit: string; basis: 'stated' | 'assumed'; source: string }[]
    results: Quantity[]
    checks: { value: string; rule: string; limit: string; is: number; limit_is: number; unit: string; margin_percent: number | null; verdict: Verdict }[]
    sensitivity: { moved_percent: number; flips: boolean; alone: string[]; not_moved: string[]; text: string }
  }[]
  assumptions: string[]; warnings: string[]; not_covered: string[]; open_questions: string[]
}
export type Procurement = {
  items: { name: string; refs: string[]; needed: number; spares: number; spares_why: string; buy: number; pages: string[]; note: string; price: string; stock: string }[]
  warnings: string[]
}
export type Diagnosis = {
  log: { lines: number; readings: number; starts: number; raw: [number, number] | null; states: Record<string, number> } | null
  causes: { rank: number; id: string; cause: string; strength: string; evidence: string[]; next: string; tells: string }[]
  opinions: { cause: string; why: string; next_check: string }[]
  opinion_note: string; warnings: string[]
}

const MARK: Record<Verdict, [string, string]> = { pass: ['OK on paper', 'text-good'], warn: ['Small margin', 'text-warn'], fail: ['Problem', 'text-bad'] }

export const CalculationView = ({ c }: { c: Calculation }) => (
  <div className="space-y-6">
    <List title="Warnings" tone="text-warn" items={c.warnings} />
    {c.calculations.map((d, i) => (
      <section key={i} className="space-y-3 border-t border-line pt-4">
        <h3 className="font-semibold">{d.name}: {d.about} <span className={MARK[d.verdict][1]}>{MARK[d.verdict][0]}</span></h3>
        <p className="break-words font-mono">{d.formula}</p>
        <List title="Result" items={d.results.map((r) => <>{r.label}: <b>{r.value === null ? 'no solution' : `${r.value} ${r.unit}`}</b></>)} />
        <List title="Checks" items={d.checks.map((k) => (
          <><span className={`font-medium ${MARK[k.verdict][1]}`}>{MARK[k.verdict][0]}.</span> {k.value} is {k.is} {k.unit}. {words(k.limit)}: {k.rule} {k.limit_is} {k.unit}.
            {k.margin_percent !== null && <span className="text-dim"> Margin {k.margin_percent}%.</span>}</>
        ))} />
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <caption className="text-left font-semibold">Inputs</caption>
            <thead className="text-dim"><tr>{['Input', 'Value', 'Basis', 'From'].map((h) => <th key={h} scope="col" className="py-1 pr-4 font-medium">{h}</th>)}</tr></thead>
            <tbody>{d.inputs.map((x) => (
              <tr key={x.name} className="border-t border-line align-top">
                <th scope="row" className="py-1.5 pr-4 font-normal">{x.label}</th>
                <td className="whitespace-nowrap py-1.5 pr-4">{x.value} {x.unit}</td>
                <td className={`py-1.5 pr-4 ${x.basis === 'assumed' ? 'text-warn' : ''}`}>{words(x.basis)}</td>
                <td className="py-1.5 text-dim">{x.source}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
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
    <div className="overflow-x-auto">
      <table className="w-full text-left">
        <caption className="text-left font-semibold">Parts to get</caption>
        <thead className="text-dim"><tr>{['Part', 'Needed', 'Spares', 'Price', 'Stock'].map((h) => <th key={h} scope="col" className="py-1 pr-4 font-medium">{h}</th>)}</tr></thead>
        <tbody>{c.items.map((x) => (
          <tr key={x.refs.join()} className="border-t border-line align-top">
            <th scope="row" className="py-1.5 pr-4 font-normal">
              <b>{x.name}</b> <span className="text-dim">{x.refs.join(', ')}. {x.note}</span>
              {x.pages.map((p) => <a key={p} href={p} target="_blank" rel="noreferrer" className="block break-all text-accent hover:underline">{p}</a>)}
            </th>
            <td className="py-1.5 pr-4">{x.needed}</td>
            <td className="py-1.5 pr-4">{x.spares}{x.spares_why && <span className="text-dim"> {x.spares_why}</span>}</td>
            <td className="py-1.5 pr-4 text-dim">{x.price}</td>
            <td className="py-1.5 text-dim">{x.stock}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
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
            <List title="Evidence" items={x.evidence} />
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
