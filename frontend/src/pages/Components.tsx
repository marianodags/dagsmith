import { useState } from 'react'
import { checkPart, reviewPart, useLoad, type PartOption, type PartRating, type PartRecord, type PartShortlist, type PartStatus } from '../api'
import { Photo, type PhotoName } from '../components/electronics/Photo'
import { Table } from '../components/Table'
import { Badge, Empty, Facts, Field, Loading, Page, Panel, Problem, Tabs, useAction, useNotify, when, words, type Tone } from '../ui'

const STATUS: Record<PartStatus, [Tone, string]> = { verified: ['good', 'Found at the maker'], partly: ['warn', 'Partly found'], unverified: ['bad', 'Not found'], stale: ['warn', 'Check is old'] }
const VERDICT: Record<PartOption['verdict'], [Tone, string]> = { fits: ['good', 'Fits'], missing_data: ['warn', 'Numbers missing'], rejected: ['bad', 'Does not fit'] }
const PHOTOS: Record<string, PhotoName> = { motor: 'motor', controller: 'esp32' } // the kinds that have a photo
const CATEGORIES = ['actuators', 'electronics', 'sensors', 'mechanical'] as const
const GROUPS: PartRating['group'][] = ['electrical', 'mechanical', 'temperature', 'dimensions']
const UNIT: Record<string, string> = { In: 'x rated current', 'min -1': 'rpm', 'Ω/1000ft': 'Ω for 1000 ft' }
const at = (tab: string, id = '') => `#/components/${tab}${id && `/${id}`}`
const go = (tab: string, id = '') => { location.hash = at(tab, id) }
const show = (value: number | string | null, unit = '') => value === null ? 'Not known' : `${typeof value === 'number' ? +value.toPrecision(3) : value} ${UNIT[unit] ?? unit}`.trim()

const Status = ({ status }: { status: PartStatus }) => <Badge tone={STATUS[status][0]} open={status !== 'verified'}>{STATUS[status][1]}</Badge>
const Source = ({ url, page, children }: { url: string; page?: number | null; children: string }) => (
  <a className="link" href={page ? `${url}#page=${page}` : url} target="_blank" rel="noreferrer">{children}{page ? `, page ${page}` : ''}<span className="sr-only"> (opens a new tab)</span></a>
)

function Review({ part }: { part: PartRecord }) {
  if (!part.needs_review) return null
  const r = part.review
  if (!r) return <Badge tone="warn" open>Needs your review</Badge>
  if (!r.current) return <Badge tone="warn" open>Changed since your review</Badge>
  return <Badge tone={r.approved ? 'good' : 'bad'}>{r.approved ? 'Approved by you' : 'Refused by you'}</Badge>
}

// --- one part ---

function Part({ part, changed }: { part: PartRecord; changed: () => Promise<void> }) {
  const check = useAction(), review = useAction(), say = useNotify()
  const lookAgain = () => check.run(async () => {
    const now = await checkPart(part.id)
    say(`${part.mpn}: ${now.ratings.filter((r) => r.proven).length} of ${now.ratings.length} numbers found`, now.status === 'verified' ? 'good' : 'warn')
    await changed()
  })
  const decide = (approved: boolean, form: HTMLFormElement | null) => {
    if (!form?.reportValidity()) return
    void review.run(async () => {
      await reviewPart(part, approved, String(new FormData(form).get('reason')))
      form.reset()
      say(`${part.mpn}: your review is saved`, 'good')
      await changed()
    })
  }
  const r = part.review
  return (
    <div className="space-y-5">
      <div>
        <p className="label">{part.manufacturer}, {part.kind_name}</p>
        <h3 className="break-words font-display text-xl font-semibold">{part.mpn}</h3>
        <p className="break-words">{part.name}</p>
        {PHOTOS[part.kind] && <div className="mt-2"><Photo name={PHOTOS[part.kind]} /></div>}
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1"><Status status={part.status} /><Review part={part} />{part.in_design && <Badge tone="accent">In the Microfactory's design</Badge>}</div>
      </div>
      {part.note && <p className="rounded-md border border-warn/40 bg-warn/10 px-3 py-2">{part.note}</p>}
      {GROUPS.map((g) => {
        const rows = part.ratings.filter((x) => x.group === g)
        return rows.length > 0 && <Table key={g} caption={words(g.charAt(0).toUpperCase() + g.slice(1))} head={['What', 'Value', "In the maker's own words"]} rows={rows.map((x) => [x.label,
          <span className="font-mono text-xs leading-5 sm:whitespace-nowrap">{show(x.value, x.unit)}</span>,
          <><span className="break-words">“{x.quote}”</span> {!x.proven && <Badge tone="bad" open>Not found</Badge>} <Source url={x.url} page={x.page}>Source</Source></>])} />
      })}
      <Facts rows={[['Checked', part.checked_at ? when(part.checked_at) : 'Never'], ['In stock', part.availability ? `${part.availability.seen}, ${part.availability.where}, ${part.availability.on}` : 'Not checked'],
        ['Maker', <span className="flex flex-wrap justify-end gap-x-3">{part.datasheet_url && <Source url={part.datasheet_url}>Data sheet</Source>}{part.product_url && <Source url={part.product_url}>Product page</Source>}</span>]]} />
      <div className="space-y-2">
        <button type="button" className="btn" disabled={check.busy} onClick={lookAgain}>{check.busy ? "Reading the maker's page…" : "Check again at the maker's page"}</button>
        <p className="text-dim">This opens the pages above now and looks for each line. It can take a minute.</p>
        <Problem>{check.error}</Problem>
      </div>
      {part.needs_review && (
        <form className="space-y-3 rounded-lg border border-line p-3.5" onSubmit={(e) => e.preventDefault()}>
          <h4 className="font-semibold">Your review</h4>
          <p className="text-dim">A wrong {part.kind_name.toLowerCase()} can hurt people or start a fire. Read the data sheet yourself. Your word counts only for this record as it is now.</p>
          {r && <p>{when(r.at)}, {r.by.charAt(0).toLowerCase() + r.by.slice(1)}: <strong>{r.approved ? 'approved' : 'refused'}</strong>. {r.reason}{!r.current && <span className="text-warn"> The record changed since, so this no longer counts.</span>}</p>}
          <Field label="Why"><textarea name="reason" required maxLength={2000} rows={2} /></Field>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn" disabled={review.busy || part.status !== 'verified'} onClick={(e) => decide(true, e.currentTarget.form)}>Approve this part</button>
            <button type="button" className="btn" disabled={review.busy} onClick={(e) => decide(false, e.currentTarget.form)}>Refuse this part</button>
          </div>
          {part.status !== 'verified' && <p className="text-warn">You can approve it once every number was found at the maker. Check it again first.</p>}
          <Problem>{review.error}</Problem>
        </form>
      )}
    </div>
  )
}

function All({ parts, item, changed }: { parts: PartRecord[]; item?: string; changed: () => Promise<void> }) {
  const [text, setText] = useState(''), [category, setCategory] = useState(''), [status, setStatus] = useState('')
  const asked = text.toLowerCase().split(/\s+/).filter(Boolean)
  const found = parts.filter((p) => (!category || p.category === category) && (!status || p.status === status) && asked.every((w) => `${p.manufacturer} ${p.mpn} ${p.name} ${p.kind_name}`.toLowerCase().includes(w)))
  const chosen = parts.find((p) => p.id === item)
  return (
    <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div className="min-w-0 space-y-4">
        <div className="flex flex-wrap items-end gap-3">
          <div role="group" aria-label="Category" className="flex flex-wrap gap-1.5">
            {['', ...CATEGORIES].map((c) => <button key={c} type="button" aria-pressed={category === c} onClick={() => setCategory(c)}
              className="rounded-full border border-line px-3 py-1 text-dim transition-colors hover:border-accent hover:text-text aria-pressed:border-accent aria-pressed:bg-accent/15 aria-pressed:text-text">
              {c ? words(c.charAt(0).toUpperCase() + c.slice(1)) : 'All'} <span className="font-mono text-xs">{c ? parts.filter((p) => p.category === c).length : parts.length}</span></button>)}
          </div>
          <input type="search" aria-label="Search parts" placeholder="Fuse, Pololu, DRV8871…" className="min-w-0 grow basis-48" value={text} onChange={(e) => setText(e.target.value)} />
          <select aria-label="Status" className="w-auto" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Every status</option>{Object.entries(STATUS).map(([k, [, name]]) => <option key={k} value={k}>{name}</option>)}</select>
        </div>
        <p role="status" className="sr-only">{found.length} parts shown</p>
        {found.length ? (
          <ul className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">
            {found.map((p) => (
              <li key={p.id}>
                <a href={at('parts', p.id)} aria-current={p.id === item ? 'true' : undefined} className="card flex h-full flex-col gap-2 hover:-translate-y-0.5 hover:border-accent/60 aria-[current]:border-accent aria-[current]:bg-accent/10">
                  <span className="label">{p.manufacturer}, {p.kind_name}</span>
                  <span className="break-words font-display text-lg leading-tight font-semibold">{p.mpn}</span>
                  <span className="break-words text-dim">{p.name}</span>
                  <span className="mt-auto flex flex-wrap gap-1.5 font-mono text-xs">{p.ratings.filter((r) => typeof r.value === 'number' && r.group !== 'temperature').slice(0, 3).map((r) => <span key={r.name} title={r.label} className="rounded bg-raised px-1.5 py-0.5">{show(r.value, r.unit)}<span className="sr-only"> {r.label}</span></span>)}</span>
                  <span className="flex flex-wrap gap-x-3 gap-y-1"><Status status={p.status} /><Review part={p} /></span>
                </a>
              </li>
            ))}
          </ul>
        ) : <Empty>No part fits this search. Dagsmith only lists parts whose maker's page it could read.</Empty>}
      </div>
      <Panel title="Chosen part" className="max-xl:-order-1 xl:sticky xl:top-0 xl:max-h-[calc(100dvh-8rem)] xl:overflow-y-auto">
        {chosen ? <Part key={chosen.id} part={chosen} changed={changed} /> : <p className="text-dim">{item ? 'There is no part with this name.' : 'Choose a part to see its numbers, each with the line it comes from.'}</p>}
      </Panel>
    </div>
  )
}

// --- the shortlist ---

/** How much room a part has. The mark stands where the check is just met. The numbers beside it say the same. */
function Room({ row }: { row: PartOption['rows'][number] }) {
  const part = (x: number) => `${Math.min(x, 3) / 3 * 100}%`
  return row.room === null ? null : (
    <span aria-hidden className="relative mt-1 block h-1.5 rounded-full bg-raised">
      <span className={`absolute inset-y-0 left-0 rounded-full ${row.result === 'pass' ? 'bg-good/80' : 'bg-bad/80'}`} style={{ width: part(row.room) }} />
      <span className="absolute -inset-y-0.5 w-0.5 bg-text" style={{ left: part(row.reserve) }} />
    </span>
  )
}

const RESULT = { pass: ['good', 'Holds'], fail: ['bad', 'Fails'], unknown: ['warn', 'Not known'] } as const
const LIMIT = { min: 'at least ', reach: 'at least ', max: 'at most ', same: '', says: '' }

function Option({ option, part, place, inDesign }: { option: PartOption; part?: PartRecord; place?: number; inDesign: boolean }) {
  const [tone, verdict] = VERDICT[option.verdict]
  return (
    <li className={`card space-y-3 ${place === 1 ? 'border-accent/60 bg-accent/5' : ''}`}>
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <div className="flex min-w-0 items-start gap-3">
          {place && <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded-full border border-accent/50 font-display font-semibold text-accent">{place}</span>}
          <div className="min-w-0"><h4 className="break-words font-semibold"><a className="link" href={at('parts', option.component_id)}>{part ? `${part.manufacturer} ${part.mpn}` : option.component_id}</a></h4><p className="break-words text-dim">{part?.name}</p></div>
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1"><Badge tone={tone} open={option.verdict === 'missing_data'}>{verdict}</Badge>{option.status !== 'verified' && <Status status={option.status} />}{part && <Review part={part} />}{inDesign && <Badge tone="accent">In the design now</Badge>}</div>
      </div>
      <p>{option.reason}.</p>
      <details>
        <summary>All {option.rows.length} checks</summary>
        <ul className="mt-2 grid gap-x-6 gap-y-3 sm:grid-cols-2">
          {option.rows.map((row) => (
            <li key={row.check} className="min-w-0">
              <span className="flex flex-wrap justify-between gap-x-3"><span className="min-w-0 break-words">{row.check}</span><Badge tone={RESULT[row.result][0]} open={row.result === 'unknown'}>{RESULT[row.result][1]}</Badge></span>
              <span className="block font-mono text-xs text-dim">{row.has === null ? 'Not given' : show(row.has, row.unit)}{row.need !== null && `, wanted ${LIMIT[row.kind]}${show(row.need, row.unit)}`}{row.reserve > 1 && `, with ${row.reserve} times reserve`}{row.room !== null && `. ${row.room.toFixed(2)} x`}</span>
              <Room row={row} />
              {row.why && <span className="block text-xs text-dim">{row.why}</span>}
            </li>
          ))}
        </ul>
      </details>
    </li>
  )
}

function Shortlists({ lists, parts, item }: { lists: PartShortlist[]; parts: PartRecord[]; item?: string }) {
  const now = lists.find((s) => s.id === item) ?? lists[0]
  if (!now) return <Empty>There is no shortlist yet.</Empty>
  const part = (id: string) => parts.find((p) => p.id === id)
  const good = now.options.filter((o) => o.verdict !== 'rejected'), bad = now.options.filter((o) => o.verdict === 'rejected')
  return (
    <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[15rem_minmax(0,1fr)]">
      <nav aria-label="What the machine needs" className="relative flex min-w-0 gap-1.5 max-lg:overflow-x-auto max-lg:pb-1 lg:flex-col">
        {lists.map((s) => {
          const top = s.options[0]
          return (
            <a key={s.id} href={at('shortlist', s.id)} aria-current={s === now ? 'true' : undefined}
              className="flex shrink-0 items-center justify-between gap-3 rounded-md border border-line px-3 py-2 transition-colors hover:border-accent aria-[current]:border-accent aria-[current]:bg-accent/15 max-lg:whitespace-nowrap">
              <span>{s.id.endsWith('_supply') ? s.job : s.name}</span><Badge tone={VERDICT[top?.verdict ?? 'rejected'][0]} open={top?.verdict === 'missing_data'}><span className="sr-only">{VERDICT[top?.verdict ?? 'rejected'][1]}</span></Badge>
            </a>
          )
        })}
      </nav>
      <div className="min-w-0 space-y-5">
        <Panel title={now.name} action={now.needs_review ? <Badge tone="warn" open>A person must agree to this part</Badge> : undefined}>
          <p className="mb-3">{now.job}.</p>
          <dl className="grid gap-2 sm:grid-cols-2 2xl:grid-cols-3">
            {now.needs.map((n) => <div key={n.name} className="min-w-0 rounded-md bg-ink/50 px-3 py-2"><dt className="break-words text-dim">{n.why}</dt><dd className="font-mono">{n.value === null ? <span className="text-warn">Not decided</span> : show(n.value, n.unit)}</dd></div>)}
          </dl>
        </Panel>
        {good.length ? <ol aria-label="Parts that no check rules out" className="space-y-3">{good.map((o, i) => <Option key={o.component_id} option={o} part={part(o.component_id)} place={i + 1} inDesign={now.in_design.includes(o.component_id)} />)}</ol> : <Empty>No part in the list fits. Another one must be found.</Empty>}
        {bad.length > 0 && <details><summary className="font-semibold">Does not fit <span className="font-normal text-dim">({bad.length})</span></summary><ul className="mt-3 space-y-3">{bad.map((o) => <Option key={o.component_id} option={o} part={part(o.component_id)} inDesign={now.in_design.includes(o.component_id)} />)}</ul></details>}
        <p className="max-w-prose text-dim">{now.order}</p>
      </div>
    </div>
  )
}

export function Components({ tab, item }: { tab?: string; item?: string }) {
  const parts = useLoad<PartRecord[]>('/components'), lists = useLoad<PartShortlist[]>('/components/shortlist')
  const changed = async () => { await Promise.all([parts.reload(), lists.reload()]) }
  const error = parts.error ?? lists.error
  const verified = parts.data?.filter((p) => p.status === 'verified').length
  return (
    <Page title="Components" art="electronics" about="Parts you can buy, with numbers that code found in their makers' own pages. Nothing here is ordered, and a price is never guessed.">
      {error && <Problem retry={() => void changed()}>{error}</Problem>}
      {parts.data && lists.data ? <>
        <p className="text-dim">{verified} of {parts.data.length} parts have every number found at the maker.</p>
        <Tabs label="Components" value={tab || 'shortlist'} onChange={(id) => go(id)} tabs={[
          { id: 'shortlist', label: 'For the Microfactory', content: <Shortlists lists={lists.data} parts={parts.data} item={tab === 'shortlist' ? item : undefined} /> },
          { id: 'parts', label: 'All parts', note: <span className="font-mono text-xs text-dim">{parts.data.length}</span>, content: <All parts={parts.data} item={tab === 'parts' ? item : undefined} changed={changed} /> },
        ]} />
      </> : !error && <Loading what="Loading the parts" lines={6} />}
    </Page>
  )
}
