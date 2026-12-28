import { Copyable, FoldedList, Table } from '../components/Table'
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

export const ConceptView = ({ c }: { c: Concepts }) => (
  <div className="space-y-4">
    <p className="font-medium">
      {c.leaders.length > 1 ? `A tie between ${c.leaders.join(' and ')}.` : `${c.leaders[0]} is in front by ${c.gap_points} points.`}{' '}
      {c.robust ? 'It stays in front when any one weight is doubled.' : <span className="text-warn">This is not a clear win. Choose it yourself.</span>}
    </p>
    <p className="text-dim">{c.label}</p>
    <Table caption="Scores from 1 to 5, in the AI model's opinion" head={['Criterion', 'Weight', ...c.concepts.map((x) => x.name)]} rows={[
      ...c.weights.map((w) => [<>{w.criterion}<span className="block text-xs font-normal text-dim">5 means: {w.five_means}</span></>, w.weight, ...c.concepts.map((x) => x.scores[w.criterion].score)]),
      ['Points of 100', '', ...c.concepts.map((x) => <b>{x.points}</b>)],
    ]} />
    {c.concepts.map((x) => (
      <details key={x.name}>
        <summary className="cursor-pointer font-semibold">{x.name}</summary>
        <p className="mt-1">{x.how_it_works}</p>
        <p><b>Weakness:</b> {x.biggest_weakness}</p>
        <Table caption="Reasons for the scores" head={['Criterion', 'Score', 'Reason']} rows={c.weights.map((w) => [w.criterion, x.scores[w.criterion].score, x.scores[w.criterion].reason])} />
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
    <Table caption="Requirements and what carries them out" head={['ID', 'Requirement', 'Linked to']} rows={c.matrix.map((m) => [
      <span className="font-mono text-xs">{m.id}</span>, m.text,
      m.links.length ? <ul className="space-y-1">{m.links.map((l) => <li key={l.element}>{l.label} <span className="break-all font-mono text-xs text-dim">{l.element}</span></li>)}</ul> : <b className="text-bad">Nothing</b>,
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
        <span className="font-mono text-xs">{n.net}</span>, n.volts === null ? n.kind : `${n.kind}, ${n.volts} V`, <span className="font-mono text-xs">{n.ends.join(', ')}</span>,
        <span className="font-mono text-xs">{n.firmware_pin ?? ''}</span>])} />
    )}
    <FoldedList title="Links Dagsmith threw away because they point to nothing" items={c.rejected_links} />
  </div>
)

export const SoftwareView = ({ c }: { c: Software }) => (
  <div className="space-y-4">
    <p>{c.purpose}.</p>
    <p>File <Copyable text={c.program} what="file path" /></p>
    <List title="How to use it" items={c.usage.map((u) => (u.startsWith('python ') ? <Copyable text={u} what="command" /> : u))} />
    <FoldedList title={`Tests on this computer with Python ${c.python}: ${c.tests.filter((t) => t.passed).length} of ${c.tests.length} passed`} items={c.tests.map((t) => <>{!t.passed && <b className="text-bad">Failed: </b>}{t.name}</>)} />
    <List title="Not tested" tone="text-warn" items={c.not_tested} />
  </div>
)

export const DocumentsView = ({ c }: { c: Documents }) => (
  <div className="space-y-4">
    <ul className="space-y-1">{[...new Set(c.documents.flatMap((d) => d.cautions))].map((x) => <li key={x} className="font-medium text-warn">{x}</li>)}</ul>
    <List title="Missing results, so these parts are not available" tone="text-warn" items={c.missing} />
    {c.documents.map((d) => (
      <details key={d.id}>
        <summary className="font-semibold">{d.title} <span className="font-normal text-dim">({d.sections.filter((s) => s.available).length} of {d.sections.length} sections available)</span></summary>
        <div className="mt-2 space-y-3">
          <p className="text-dim">File <Copyable text={d.file} what="file path" /></p>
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
