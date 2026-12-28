import type { Artifact, Check } from '../api'
import { Badge, words, type Tone } from '../ui'
import { Table } from './Table'

// How far each result was really checked, in words that promise no more than that.
export const PROOF: Record<string, string> = {
  proposed: 'This is a proposal, nothing in it has been tested.',
  sources_checked: "Every number was found in the maker's own document.",
  partly_confirmed: 'Some numbers were not found in a document. Check them yourself.',
  static_checked: 'Checked by design rules on paper. Not simulated, not built.',
  compiled: 'It compiled. It has never run on a board.',
  logic_tested: 'The decision logic passed on this computer. The real hardware is not tested.',
  audited_on_paper: 'Checked on paper. Nothing is physically verified.',
  traced_on_paper: 'Traced on paper. The links are a model opinion. Nothing was built.',
  assembled: 'Put together from the other results. It adds no proof of its own.',
  logic_simulated: 'The firmware logic ran against invented soil. The circuit was not simulated.',
  simulated: 'The firmware logic ran against invented soil, and the pump switch ran in ngspice with generic parts. Nothing real was tested.',
  calculated: 'Calculated with textbook formulas on paper. Not a certification, nothing was tested.',
  diagnosed: 'Likely causes, not proven. The next measurement decides.',
  problems_found: 'The auditor found problems. Do not build this yet.',
}

const STEPS = ['Generated', 'Checked by rules or sources', 'Compiled', 'Simulated', 'Tested on this computer', 'Audited on paper', 'Physically verified']
/** The one step that each state proves. No state may ever reach the last one: only a person can, with a real test. */
const REACHED: Record<string, number> = {
  proposed: 0, partly_confirmed: 0, traced_on_paper: 0, assembled: 0, diagnosed: 0, sources_checked: 1, static_checked: 1, calculated: 1,
  compiled: 2, logic_simulated: 3, simulated: 3, logic_tested: 4, audited_on_paper: 5, problems_found: 5,
}

/** Marks only the step that this result's own state proves. Steps before it are not marked: a compiled file was not checked by rules. */
export function Proof({ a }: { a: Pick<Artifact, 'state'> }) {
  const bad = a.state === 'problems_found'
  return (
    <div className="space-y-2 rounded-md border border-line bg-ink/40 px-3 py-2">
      <ol aria-label="How far this result was checked" className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {STEPS.map((step, i) => (
          <li key={step} aria-current={REACHED[a.state] === i ? 'step' : undefined}>
            {REACHED[a.state] === i ? <Badge tone={bad ? 'bad' : 'accent'}>{step}{bad && ', problems found'}</Badge> : <Badge tone="dim" open><span className="font-normal">{step}</span></Badge>}
          </li>
        ))}
      </ol>
      <p>{PROOF[a.state] ?? words(a.state)}</p>
      <p className="text-xs text-dim">Only the filled step was reached by this result. Dagsmith never marks anything as physically verified. You report real tests in the Safety center.</p>
    </div>
  )
}

type Verdict = Check['result']
export const RANK: Record<Verdict, number> = { fail: 0, warn: 1, pass: 2 }
const MARK: Record<Verdict, [string, Tone]> = { pass: ['OK', 'good'], warn: ['Look', 'warn'], fail: ['Problem', 'bad'] }

export function tally(verdicts: Verdict[]) {
  const count = (v: Verdict) => verdicts.filter((x) => x === v).length
  return `${count('fail')} with a problem, ${count('warn')} to look at, ${count('pass')} OK`
}

/** Problems first, then warnings, then what passed. */
export const Checks = ({ checks, title = 'Checks' }: { checks: Check[]; title?: string }) => checks.length > 0 && (
  <Table caption={`${title}: ${tally(checks.map((c) => c.result))}`} head={['Result', 'Check', 'Detail']} rows={[...checks].sort((a, b) => RANK[a.result] - RANK[b.result])
    .map((c) => [<Badge tone={MARK[c.result][1]}>{MARK[c.result][0]}</Badge>, c.name, <span className="break-words text-dim">{c.detail}</span>])} />
)
