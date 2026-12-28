import type { ReactNode } from 'react'
import { List } from '../ui'

export type Concepts = {
  label: string; weights: { criterion: string; weight: number; five_means: string }[]
  concepts: { name: string; how_it_works: string; biggest_weakness: string; points: number; scores: Record<string, { score: number; reason: string }> }[]
  leaders: string[]; gap_points: number; close_call: boolean; robust: boolean
  sensitivity: { criterion: string; leaders: string[]; changes: boolean }[]
}
export type Systems = {
  label: string; linked: number; rejected_links: string[]; gaps: string[]
  matrix: { id: string; text: string; links: { element: string; artifact: string; label: string }[] }[]
  interfaces: { net: string; kind: string; volts: number | null; ends: string[]; firmware_pin: string | null }[]
  power: {
    rows: { ref: string; name: string; ma: number; times: number; worst_ma: number; confirmed: boolean }[]
    total_ma: number; supply_ma: number; spare_ma: number; assumption: string
  } | null
}
export type Software = { program: string; purpose: string; reads: string; python: string; tests: { name: string; passed: boolean }[]; usage: string[]; not_tested: string[] }
export type Documents = {
  missing: string[]
  documents: { id: string; title: string; file: string; cautions: string[]; sections: { title: string; source: string; available: boolean; lines: string[] }[] }[]
}

const Table = ({ caption, head, rows }: { caption: string; head: string[]; rows: ReactNode[][] }) => (
  <div className="overflow-x-auto">
    <table className="w-full text-left">
      <caption className="text-left font-semibold">{caption}</caption>
      <thead className="text-dim"><tr>{head.map((h) => <th key={h} scope="col" className="py-1 pr-4 font-medium">{h}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => (
        <tr key={i} className="border-t border-line align-top">
          {r.map((x, j) => (j ? <td key={j} className="py-1.5 pr-4">{x}</td> : <th key={j} scope="row" className="py-1.5 pr-4 font-medium">{x}</th>))}
        </tr>
      ))}</tbody>
    </table>
  </div>
)

export const ConceptView = ({ c }: { c: Concepts }) => (
  <div className="space-y-4">
    <p className="font-medium">
      {c.leaders.length > 1 ? `A tie between ${c.leaders.join(' and ')}.` : `${c.leaders[0]} is in front by ${c.gap_points} points.`}{' '}
      {c.robust ? 'It stays in front when any one weight is doubled.' : <span className="text-warn">This is not a clear win. Choose it yourself.</span>}
    </p>
    <p className="text-dim">{c.label}</p>
    <Table caption="Scores from 1 to 5, in the AI model's opinion" head={['Criterion', 'Weight', ...c.concepts.map((x) => x.name)]} rows={[
      ...c.weights.map((w) => [<span title={`5 means: ${w.five_means}`}>{w.criterion}</span>, w.weight, ...c.concepts.map((x) => x.scores[w.criterion].score)]),
      ['Points of 100', '', ...c.concepts.map((x) => <b>{x.points}</b>)],
    ]} />
    {c.concepts.map((x) => (
      <details key={x.name}>
        <summary className="cursor-pointer font-semibold">{x.name}</summary>
        <p className="mt-1">{x.how_it_works}</p>
        <p><b>Weakness:</b> {x.biggest_weakness}</p>
        <List title="Reasons for the scores" items={c.weights.map((w) => `${w.criterion}: ${x.scores[w.criterion].reason}`)} />
      </details>
    ))}
    <List title="The result changes if" tone="text-warn" items={c.sensitivity.filter((s) => s.changes).map((s) => `${s.criterion} counts twice: then ${s.leaders.join(' and ')} leads`)} />
  </div>
)

export const SystemsView = ({ c }: { c: Systems }) => (
  <div className="space-y-4">
    <p className="font-medium">{c.linked} of {c.matrix.length} requirements are linked to something in the design.</p>
    <p className="text-dim">{c.label}</p>
    <List title="Gaps" tone="text-warn" items={c.gaps} />
    <Table caption="Requirements and what carries them out" head={['Requirement', 'Linked to']} rows={c.matrix.map((m) => [
      `${m.id} ${m.text}`,
      m.links.length ? <ul className="space-y-1">{m.links.map((l) => <li key={l.element}>{l.label} <span className="text-dim">({l.element})</span></li>)}</ul> : <b className="text-bad">Nothing</b>,
    ])} />
    {c.power && (
      <div className="space-y-1">
        <Table caption="Power, worst case on paper" head={['Part', 'Current', 'Worst case']} rows={[
          ...c.power.rows.map((r) => [`${r.ref} ${r.name}`, <>{r.ma} mA{!r.confirmed && <b className="text-warn"> Not confirmed</b>}</>, `${r.worst_ma} mA`]),
          ['Total', '', `${c.power.total_ma} mA of ${c.power.supply_ma} mA, ${c.power.spare_ma} mA spare`],
        ]} />
        <p className="text-dim">{c.power.assumption}.</p>
      </div>
    )}
    {c.interfaces.length > 0 && (
      <Table caption="Connections between parts" head={['Net', 'Kind', 'Joins', 'Firmware name']} rows={c.interfaces.map((n) => [
        n.net, n.volts === null ? n.kind : `${n.kind}, ${n.volts} V`, n.ends.join(', '), n.firmware_pin ?? ''])} />
    )}
    <List title="Links Dagsmith threw away because they point to nothing" items={c.rejected_links} />
  </div>
)

export const SoftwareView = ({ c }: { c: Software }) => (
  <div className="space-y-4">
    <p>{c.purpose}.</p>
    <p>File <span className="break-all font-mono">{c.program}</span></p>
    <List title="How to use it" items={c.usage.map((u) => (u.startsWith('python ') ? <code className="break-all font-mono">{u}</code> : u))} />
    <List title={`Tests on this computer with Python ${c.python}: ${c.tests.filter((t) => t.passed).length} of ${c.tests.length} passed`} items={c.tests.map((t) => t.name)} />
    <List title="Not tested" tone="text-warn" items={c.not_tested} />
  </div>
)

export const DocumentsView = ({ c }: { c: Documents }) => (
  <div className="space-y-4">
    <ul className="space-y-1">{[...new Set(c.documents.flatMap((d) => d.cautions))].map((x) => <li key={x} className="font-medium text-warn">{x}</li>)}</ul>
    <List title="Missing results, so these parts are not available" tone="text-warn" items={c.missing} />
    {c.documents.map((d) => (
      <details key={d.id}>
        <summary className="cursor-pointer font-semibold">{d.title}</summary>
        <div className="mt-2 space-y-3">
          <p className="text-dim">File <span className="break-all font-mono">{d.file}</span></p>
          {d.sections.map((s) => (
            <div key={s.title}>
              <List title={s.title} tone={s.available ? '' : 'text-dim'} items={s.lines} />
              {s.available && <p className="text-dim">Source: {s.source}</p>}
            </div>
          ))}
        </div>
      </details>
    ))}
  </div>
)
