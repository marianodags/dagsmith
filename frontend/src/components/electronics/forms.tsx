import { Field } from '../../ui'
import type { Kind } from './types'
import { read, write } from './units'

/** One setting. `number` is written as 10k or 4.7u, `options` are a fixed choice, `flag` is yes or no. */
export type Spec = { id: string; label: string; type: 'number' | 'count' | 'text' | 'flag' | [string, string][]; hint?: string; optional?: boolean; first?: string; names?: 'sources' | 'signals' }
export type Texts = Record<string, string>

const SWEEP: Spec[] = [
  { id: 'start', label: 'From (Hz)', type: 'number', first: '10' }, { id: 'stop', label: 'To (Hz)', type: 'number', first: '1meg' },
  { id: 'sweep', label: 'Points stand', type: [['dec', 'in each decade'], ['oct', 'in each octave'], ['lin', 'evenly, in all']] }, { id: 'points', label: 'How many', type: 'count', first: '20' },
]
/** The settings that `plan` in backend/dagsmith/spice.py reads. */
export const ANALYSIS: Record<Kind, Spec[]> = {
  op: [],
  dc: [{ id: 'source', label: 'Source to change', type: 'text', names: 'sources' }, { id: 'step', label: 'Step', type: 'number', first: '0.1' }, { id: 'start', label: 'From', type: 'number', first: '0' }, { id: 'stop', label: 'To', type: 'number', first: '5' }],
  tran: [{ id: 'step', label: 'Time step (s)', type: 'number', first: '1u' }, { id: 'stop', label: 'End time (s)', type: 'number', first: '1m' }, { id: 'start', label: 'Keep from (s)', type: 'number', optional: true },
    { id: 'max_step', label: 'Longest step (s)', type: 'number', optional: true }, { id: 'uic', label: 'Start from the given start values, not from a settled circuit', type: 'flag' }],
  ac: SWEEP,
  noise: [{ id: 'output', label: 'Output', type: 'text', names: 'signals', hint: 'For example v(out)' }, { id: 'source', label: 'Input source', type: 'text', names: 'sources' }, ...SWEEP],
}

const WHAT: Record<string, string> = {
  at: 'Value at a point', max: 'Highest value', min: 'Lowest value', pp: 'Lowest to highest', avg: 'Mean', rms: 'RMS', max_at: 'Place of the highest', min_at: 'Place of the lowest',
  rise_time: 'Rise time, 10 to 90 %', fall_time: 'Fall time, 90 to 10 %', phase: 'Phase at a point', freq_3db: 'Upper -3 dB frequency', total: 'Total noise',
}
const DC = ['at', 'max', 'min', 'pp', 'avg', 'rms', 'max_at', 'min_at']
/** `MEASURES` in spice.py. */
const MEASURES: Record<Kind, string[]> = { op: ['at'], dc: DC, tran: [...DC, 'rise_time', 'fall_time'], ac: ['at', 'max', 'min', 'max_at', 'min_at', 'phase', 'freq_3db'], noise: ['at', 'max', 'min', 'total'] }
const AXIS: Record<Kind, string> = { op: '', dc: 'source value', tran: 's', ac: 'Hz', noise: 'Hz' }
/** The settings of one measure. A place is asked only where the measure needs one. */
export const measureSpecs = (kind: Kind, what = ''): Spec[] => [
  { id: 'kind', label: 'What', type: MEASURES[kind].map((m): [string, string] => [m, kind === 'op' ? 'Value' : WHAT[m]]) },
  { id: 'signal', label: 'Signal', type: 'text', ...(kind === 'noise' ? { type: [['onoise', 'At the output'], ['inoise', 'Seen at the input']] as [string, string][] } : { names: 'signals' as const, hint: 'v(net), v(a,b) or i(source)' }) },
  ...(kind === 'op' ? [] : what === 'at' || what === 'phase' ? [{ id: 'at', label: `At (${AXIS[kind]})`, type: 'number' as const }]
    : [{ id: 'from', label: `From (${AXIS[kind]})`, type: 'number' as const, optional: true }, { id: 'to', label: `To (${AXIS[kind]})`, type: 'number' as const, optional: true }]),
  { id: 'expected', label: 'Expected', type: 'number', optional: true }, { id: 'tolerance_percent', label: 'Tolerance %', type: 'number', optional: true },
  { id: 'name', label: 'Name', type: 'text', optional: true },
]

export const blank = (specs: Spec[]): Texts => Object.fromEntries(specs.map((s) => [s.id, s.first ?? (Array.isArray(s.type) && !s.optional ? s.type[0][0] : '')]))
/** Values from the server as the person would type them. */
export const unpack = (specs: Spec[], from: Record<string, unknown>): Texts => Object.fromEntries(specs.map(({ id, type }) => {
  const v = from[id]
  return [id, v === undefined || v === null ? '' : type === 'flag' ? (v ? 'yes' : '') : typeof v === 'number' ? (type === 'count' || id === 'tolerance_percent' ? String(v) : write(v)) : String(v)]
}))
/** What was typed as values for the server. Says which field is wrong. */
export const pack = (specs: Spec[], texts: Texts): Record<string, unknown> => Object.fromEntries(specs.flatMap(({ id, label, type, optional }): [string, unknown][] => {
  const text = (texts[id] ?? '').trim()
  if (type === 'flag') return text ? [[id, true]] : []
  if (!text) { if (optional) return []; throw new Error(`${label}: this is empty.`) }
  if (type !== 'number' && type !== 'count') return [[id, text]]
  const n = read(text)
  if (n === undefined || (type === 'count' && !Number.isInteger(n))) throw new Error(`${label}: "${text}" is not ${type === 'count' ? 'a whole number' : 'a number. Write it like 10k, 4.7u or 1meg'}.`)
  return [[id, n]]
}))

export const Fields = ({ specs, texts, set, lists }: { specs: Spec[]; texts: Texts; set: (t: Texts) => void; lists: { sources: string; signals: string } }) => (
  <div className="grid grid-cols-2 gap-3">{specs.map((s) => {
    const put = (v: string) => set({ ...texts, [s.id]: v }), value = texts[s.id] ?? ''
    return s.type === 'flag'
      ? <label key={s.id} className="col-span-2 inline-flex items-center gap-2"><input type="checkbox" checked={!!value} onChange={(e) => put(e.target.checked ? 'yes' : '')} />{s.label}</label>
      : <Field key={s.id} label={s.label + (s.optional ? ' (optional)' : '')} hint={s.hint}>{Array.isArray(s.type)
        ? <select value={value} onChange={(e) => put(e.target.value)}>{s.optional && <option value="">Not set</option>}{s.type.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select>
        : <input value={value} onChange={(e) => put(e.target.value)} list={s.names && lists[s.names]} autoComplete="off" spellCheck={false} className="font-mono" />}</Field>
  })}</div>
)
