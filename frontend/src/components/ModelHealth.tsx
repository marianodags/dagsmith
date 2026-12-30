import { useEffect, useState } from 'react'
import { call, useLoad, type ModelState, type ProviderHealth, type ProviderUse } from '../api'
import { ago, Badge, Empty, Loading, Panel, Problem, useAction, useNotify, type Tone } from '../ui'
import { MODELS_CHANGED } from './StatusBar'

const WHY: Record<string, string> = {
  not_found: 'The provider no longer has this model.', rate_limited: 'Too many requests. The provider asked for a pause.',
  quota: 'The free or paid amount of this model is used up.', server: 'The provider had an error of its own.', timeout: 'It did not answer in time.',
  unreachable: 'The provider cannot be reached.', auth: 'The provider refused the key.', too_long: 'The question was too long for it.',
  bad_request: 'It refused the question.', unreadable: 'Its answer could not be read.',
}
const count = (n: number) => n.toLocaleString()
const short = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1000 ? `${Math.round(n / 1000)}k` : String(n))

/** "1:05" up to an hour, then "3 h 20 min". A refused key has no end by itself. */
export function countdown(until: string, now: number) {
  const s = Math.max(0, Math.round((Date.parse(until) - now) / 1000))
  if (s > 172_800) return ''
  return s < 3600 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}` : `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`
}

function light(p: ProviderHealth): [Tone, string] {
  if (p.key_refused) return ['bad', 'Key refused']
  if (p.reachable === false) return ['bad', 'Not reached']
  if (p.reachable === null) return ['dim', 'Not asked yet']
  return p.last_error || p.resting ? ['warn', 'Working, with some models out'] : ['good', 'Working']
}

const Figure = ({ label, value, tone }: { label: string; value: number; tone: string }) => (
  <div className="rounded-md border border-line/70 bg-ink/50 px-3 py-2"><dd className={`font-display text-2xl leading-tight font-semibold tabular-nums ${tone}`}>{count(value)}</dd><dt className="text-xs text-dim">{label}</dt></div>
)

function Success({ label, use }: { label: string; use: ProviderUse }) {
  const percent = use.success === null ? null : Math.round(use.success * 100)
  return (
    <div>
      <div className="flex flex-wrap justify-between gap-x-3"><span className="text-dim">{label}</span>
        <span className="tabular-nums">{percent === null ? 'No calls' : `${percent}% of ${count(use.calls)} calls answered`}</span></div>
      <div aria-hidden className="mt-1 flex h-2 overflow-hidden rounded-full bg-raised">
        {percent !== null && <><span className="bg-good" style={{ width: `${percent}%` }} /><span className="flex-1 bg-bad/70" /></>}</div>
      {use.calls > 0 && <p className="mt-0.5 text-xs text-dim">Tokens: {short(use.tokens_in)} sent, {short(use.tokens_out)} received</p>}
    </div>
  )
}

const STATE: Record<ModelState['status'], [Tone, string]> = { ok: ['good', 'Answered'], resting: ['warn', 'Resting'], failing: ['bad', 'Failed last time'], unknown: ['dim', 'Not asked yet'] }

function ModelRow({ m, now, busy, retry }: { m: ModelState; now: number; busy: boolean; retry: () => void }) {
  const [tone, label] = STATE[m.status]
  const left = m.rest_until && countdown(m.rest_until, now)
  return (
    <li className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 py-2.5">
      <div className="min-w-0 flex-1 basis-56">
        <p className="font-mono text-xs leading-5 font-medium break-all">{m.model}</p>
        <p className="text-xs text-dim">{m.context ? `Takes ${short(m.context)} tokens` : 'Size not stated'}{m.listed === false && ', not offered now'}{m.last_ok && `, answered ${ago(m.last_ok)}`}</p>
        {m.kind && <p>{WHY[m.kind] ?? 'It failed.'} {m.last_fail && <span className="text-dim">{ago(m.last_fail)}</span>}</p>}
        {m.error && <details className="text-xs text-dim"><summary aria-label={`What the provider said about ${m.model}`}>What the provider said</summary><p className="mt-1 max-h-32 overflow-y-auto break-words">{m.error}</p></details>}
      </div>
      <div className="flex items-center gap-3">
        <Badge tone={tone} open={m.status !== 'ok'}>{label}{left && <span className="font-mono tabular-nums">{left}</span>}</Badge>
        {m.status === 'resting' && <button type="button" className="btn" disabled={busy} aria-label={`Retry ${m.model}`} onClick={retry}>Retry</button>}
      </div>
    </li>
  )
}

function ProviderCard({ p, now, reload }: { p: ProviderHealth; now: number; reload: () => Promise<unknown> }) {
  const { busy, error, run } = useAction()
  const say = useNotify()
  const [tone, label] = light(p)
  const retry = (model: string | null) => run(async () => {
    await call(`/providers/${p.id}/models/retry`, 'POST', { model })
    say(model ? `${model} may be asked again` : `All models of ${p.name} may be asked again`, 'good')
    await reload()
  })
  const refresh = () => run(async () => {
    const { offered } = await call<{ offered: number }>(`/providers/${p.id}/refresh`, 'POST')
    say(`${p.name} offers ${count(offered)} models`, 'good')
    await reload()
  })
  const pick = (on: boolean) => run(async () => { await call(`/providers/${p.id}`, 'PATCH', { auto_pick: on }); await reload() })
  return (
    <article aria-label={p.name} className="card space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0"><h3 className="font-display text-base font-semibold">{p.name}</h3><Badge tone={tone} open={tone === 'dim'}>{label}</Badge></div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" disabled={busy} aria-label={`Refresh the models of ${p.name}`} onClick={refresh}>{busy ? 'Working…' : 'Refresh'}</button>
          {(p.key_refused || p.models.some((m) => m.status === 'resting')) && <button type="button" className="btn" disabled={busy} aria-label={`Retry all models of ${p.name}`} onClick={() => retry(null)}>Retry all</button>}
        </div>
      </header>
      <Problem>{error}</Problem>
      {p.key_refused && <p className="text-bad">Save a new key under AI providers, or press Retry all if the key is good.</p>}
      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <dl className="grid grid-cols-3 gap-2">
            <Figure label="Offered" value={p.listed} tone="" /><Figure label="Free to ask" value={p.usable} tone="text-good" /><Figure label="Resting" value={p.resting} tone={p.resting ? 'text-warn' : 'text-dim'} />
          </dl>
          <p className="mt-1.5 text-xs text-dim">{p.checked_at ? `Model list read ${ago(p.checked_at)}` : 'Model list not read yet. Press Refresh.'}</p>
        </div>
        <div className="space-y-3"><Success label="Last 24 hours" use={p.day} /><Success label="Last 7 days" use={p.week} /></div>
      </div>
      <label className="flex items-start gap-3 rounded-md border border-line/70 px-3 py-2">
        <input type="checkbox" role="switch" className="mt-1 shrink-0" checked={p.auto_pick} disabled={busy} aria-label={`Let Dagsmith pick another model when this one fails, for ${p.name}`} onChange={(e) => void pick(e.target.checked)} />
        <span><span className="block font-medium">Let Dagsmith pick another model when this one fails</span>
          <span className="block text-dim">Your text can then go to any fitting model of {p.name}, and a paid model costs money. Only models that state their size are used, and the provider’s own “auto”.</span></span>
      </label>
      {p.last_error && <p><span className="text-dim">Last error, {ago(p.last_error.at)}: </span><span className="font-mono text-xs break-all">{p.last_error.model}</span>. {WHY[p.last_error.kind] ?? p.last_error.error}</p>}
      {p.models.length > 0 && <ul aria-label={`Models of ${p.name}`} className="max-h-[28rem] divide-y divide-line/60 overflow-y-auto border-t border-line/60">
        {p.models.map((m) => <ModelRow key={m.model} m={m} now={now} busy={busy} retry={() => retry(m.model)} />)}</ul>}
    </article>
  )
}

export function ModelHealth() {
  const { data, error, reload } = useLoad<ProviderHealth[]>('/providers/health')
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const tick = setInterval(() => setNow(Date.now()), 1000)
    const look = setInterval(() => { if (!document.hidden) void reload() }, 15_000)
    const changed = () => void reload()
    addEventListener(MODELS_CHANGED, changed)
    return () => { clearInterval(tick); clearInterval(look); removeEventListener(MODELS_CHANGED, changed) }
  }, [reload])
  return (
    <Panel title="Model health" action={data && <Badge tone="accent" live>Updates by itself</Badge>}>
      <p className="mb-3 text-dim">How each provider did when Dagsmith really asked it. A model that fails rests for a while, and a task goes on with the next one that fits.</p>
      <Problem retry={() => void reload()}>{error}</Problem>
      {!data && !error && <Loading what="Loading model health" />}
      {data?.length === 0 && <Empty>No provider yet. Add one above.</Empty>}
      <div className="space-y-4">{data?.map((p) => <ProviderCard key={p.id} p={p} now={now} reload={reload} />)}</div>
    </Panel>
  )
}
