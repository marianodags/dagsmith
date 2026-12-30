import type { ReactNode } from 'react'
import type { Audit, Evidence, Judged } from '../api'
import { Icon } from '../components/Icon'
import { Checks } from '../components/Proof'
import { Badge, List, type Tone } from '../ui'

const CHIP: Record<string, string> = {
  PASS: 'border-good/60 bg-good/15 text-good', FAIL: 'border-bad/70 bg-bad/20 text-bad', BLOCKED: 'border-warn/60 bg-warn/15 text-warn',
  'NOT TESTED': 'border-accent/50 bg-accent/10 text-accent', 'NOT APPLICABLE': 'border-line bg-ink/40 text-dim',
}
const Chip = ({ verdict }: { verdict: string }) => <span className={`inline-block whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold ${CHIP[verdict] ?? CHIP['NOT APPLICABLE']}`}>{verdict}</span>
const FOUND: Record<Evidence['result'], [string, Tone]> = { pass: ['Holds', 'good'], fail: ['Does not hold', 'bad'], missing: ['Missing', 'dim'], blocked: ['Blocked', 'warn'] }

const Item = ({ e }: { e: Evidence }) => (
  <li className="space-y-0.5 rounded-md border border-line p-2">
    <p className="flex flex-wrap items-baseline gap-x-2"><Badge tone={FOUND[e.result][1]}>{FOUND[e.result][0]}</Badge><span className="font-medium">{e.name}</span></p>
    <p className="break-words text-dim">{e.detail}</p>
    <p className="break-all text-xs text-dim">{[e.method, e.level, e.source.artifact && `${e.source.artifact}${e.source.version ? ` version ${e.source.version}` : ''}`, e.source.file, e.source.sha256 && `SHA-256 ${e.source.sha256.slice(0, 16)}`].filter(Boolean).join(' \u00b7 ')}</p>
  </li>
)

/** One line that opens: the verdict is always in sight, the evidence is one key press away. */
function Line({ name, x, items, children }: { name: ReactNode; x: Judged; items: Map<string, Evidence>; children?: ReactNode }) {
  const proof = (x.evidence ?? []).flatMap((id) => items.get(id) ?? [])
  const c = x.completeness
  return (
    <li>
      <details className="rounded-md border border-line bg-ink/30 px-3 py-2 open:border-accent/50" open={x.verdict === 'FAIL' || undefined}>
        <summary>
          <span className="inline-flex max-w-[calc(100%-1.25rem)] flex-wrap items-baseline gap-x-3 gap-y-1 align-top">
            <Chip verdict={x.verdict} /><span className="min-w-0 break-words">{name}</span>
            <span className="text-xs text-dim">{x.level}{x.confidence === 'lowered' && <span className="text-warn">, trust lowered</span>}</span>
          </span>
        </summary>
        <div className="mt-2 space-y-2 border-t border-line pt-2">
          <p className={x.verdict === 'FAIL' ? 'text-bad' : ''}>{x.reason}</p>
          {children}
          {c && <p className="text-xs text-dim">Evidence found: {c.found} of {c.needed}.{c.missing.length > 0 && ` Missing: ${c.missing.join(', ')}.`}{!!x.method?.length && ` Method: ${x.method.join(', ')}.`}</p>}
          {proof.length > 0 && <ul aria-label="Evidence" className="space-y-1.5">{proof.map((e) => <Item key={e.id} e={e} />)}</ul>}
        </div>
      </details>
    </li>
  )
}

/** An audit whose verdicts come from Dagsmith's own rules. A model can only stand beside them with an opinion. */
export function AuditJudged({ a, opinions }: { a: Audit; opinions: Record<string, [string, Tone]> }) {
  const items = new Map((a.evidence ?? []).map((e) => [e.id, e]))
  const count = (v: string) => a.requirements.filter((r) => r.verdict === v).length
  const ai = a.ai_review
  return (
    <div className="space-y-5">
      <p className="font-medium">{a.conclusion}</p>
      {ai && (
        <p role="note" aria-label="AI review" className={`flex items-start gap-2 rounded-md border px-3 py-2 ${ai.done ? 'border-teal/50 bg-teal/10' : 'border-line bg-ink/40'}`}>
          <Icon name="agents" /><span className="min-w-0 break-words">{ai.done && <><b>AI review done, {ai.model}.</b> </>}{ai.reason.replace(/\.$/, '')}. The verdicts below come from: {a.reviewer}.</span>
        </p>
      )}
      {a.requirements.length > 0 && (
        <section aria-label="Requirements" className="space-y-2">
          <h3 className="font-semibold">Requirements</h3>
          <ul aria-label="Verdicts" className="flex flex-wrap gap-2">{Object.keys(CHIP).filter(count).map((v) => <li key={v} className="flex items-center gap-1"><b>{count(v)}</b><Chip verdict={v} /></li>)}</ul>
          <ul className="space-y-1.5">
            {a.requirements.map((r) => (
              <Line key={r.id} x={r} items={items} name={<><span className="font-mono text-xs">{r.id}</span> {r.text}</>}>
                {r.acceptance && <p className="text-dim">Accepted when: {r.acceptance}</p>}
                {r.ai && <div className="border-l-2 border-teal pl-3"><p className="text-xs font-medium text-teal">The AI model's opinion: {(opinions[r.ai.verdict] ?? [r.ai.verdict])[0]}</p><p className="break-words text-dim">{r.ai.reason}</p>{r.ai.quote && <p className="text-dim">From {r.ai.source}: <q className="break-words font-mono text-xs">{r.ai.quote}</q></p>}</div>}
              </Line>
            ))}
          </ul>
        </section>
      )}
      {!!a.safety?.length && (
        <section aria-label="Protections" className="space-y-2">
          <h3 className="font-semibold">Protections</h3>
          <p className="text-dim">A protection that works in the simulation is not proof that the real one works.</p>
          <ul className="space-y-1.5">{a.safety.map((x) => <Line key={x.id} x={x} items={items} name={x.name} />)}</ul>
        </section>
      )}
      <Checks checks={a.checks} />
      <List title="Calculations that failed or are missing" tone="text-warn" items={a.calculations_failed ?? []} />
      <List title="Concerns, in the AI model's opinion" items={a.concerns} />
    </div>
  )
}
