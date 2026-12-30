import { useEffect, useRef, useState } from 'react'
import { call, type Cameras, type Look, type VisionSample, type VisionScore } from '../../api'
import { useStill } from '../../motion'
import { Badge, Empty, Facts, Field, List, Loading, Panel, Problem, useAction, words } from '../../ui'
import { useWork } from '../../work'
import { Table } from '../Table'

const PAINT: Record<string, string> = { red: '#ff5d5d', green: '#4fd17a', blue: '#5b8cff', unknown: '#c3cede', several: '#f3b84b', none: '#8fa0bd', failed: '#f16d76' }
const cap = (s: string) => words(s.charAt(0).toUpperCase() + s.slice(1))
const NAMES: Record<string, string> = { none: 'No object', several: 'Several objects', failed: 'No usable picture' }
const name = (category: string) => NAMES[category] ?? cap(category)
const percent = (n: number | null) => (n === null ? 'No picture' : `${Math.round(n * 1000) / 10}%`)
const SAMPLES = 20 // one of each kind of drawn picture
const MAX_MB = 10

/** The picture with what the rules found drawn over it. The sentence beside it says the same in words. */
function Seen({ look }: { look: Look }) {
  const still = useStill(), color = PAINT[look.category] ?? PAINT.unknown
  if (!look.picture) return <div className="grid aspect-4/3 place-items-center rounded-lg border border-dashed border-line px-4 text-center text-dim">There is no picture to show.</div>
  const [x, y, w, h] = look.box ?? [0, 0, 0, 0], below = y < 46
  return (
    <svg viewBox="0 0 640 480" className="w-full rounded-lg border border-line" role="img" aria-label={`${name(look.category)}, shape ${look.shape}`}>
      <image href={look.picture} width="640" height="480" />
      {look.box && <>
        <path d={`M${x} ${y + 22}V${y}h22M${x + w - 22} ${y}h22v22M${x + w} ${y + h - 22}v22h-22M${x + 22} ${y + h}H${x}v-22`} fill="none" stroke={color} strokeWidth="4" />
        {look.outline.length > 2 && <polygon points={look.outline.join(' ')} fill={color} fillOpacity="0.12" stroke={color} strokeWidth="3" strokeLinejoin="round" strokeDasharray="10 6">
          {!still && <animate attributeName="stroke-dashoffset" from="32" to="0" dur="1.2s" repeatCount="indefinite" />}</polygon>}
        {look.centre && <path d={`M${look.centre[0] - 9} ${look.centre[1]}h18M${look.centre[0]} ${look.centre[1] - 9}v18`} stroke="#fff" strokeWidth="2.5" />}
        <text x={Math.min(x, 420)} y={below ? y + h + 28 : y - 12} fontSize="24" fontWeight="600" fill={color} stroke="#050a13" strokeWidth="5" paintOrder="stroke">{name(look.category)} {look.shape !== 'unknown' ? look.shape : ''}</text>
      </>}
    </svg>
  )
}

function Meter({ label, value }: { label: string; value: number }) {
  return (
    <div><div className="flex justify-between"><span className="text-dim">{label}</span><span className="font-mono text-xs leading-5">{Math.round(value * 100)}%</span></div>
      <div className="relative h-2 rounded-full bg-raised" aria-hidden><div className={`h-2 rounded-full transition-[width] duration-500 ${value >= 0.7 ? 'bg-accent' : 'bg-dim'}`} style={{ width: `${value * 100}%` }} /><span className="absolute -top-1 left-[70%] h-4 w-0.5 bg-text" /></div></div>
  )
}

export function Verdict({ look, truth }: { look: Look; truth?: VisionSample }) {
  return (
    <div className="grid items-start gap-5 md:grid-cols-[3fr_2fr]">
      <Seen look={look} />
      <div className="min-w-0 space-y-4" aria-live="polite">
        <p className="flex items-center gap-2 text-lg font-medium" style={{ color: PAINT[look.category] }}><span aria-hidden className={`size-2.5 rounded-full border border-current ${look.category === 'unknown' ? '' : 'bg-current'}`} />{name(look.category)}</p>
        <p className="break-words">{look.why}.</p>
        <Meter label="Sure of the colour" value={look.confidence} />
        <Meter label="Sure of the shape" value={look.shape_confidence} />
        <p className="text-dim">The line stands at 70%. Below it nothing gets a name.</p>
        <Facts mono rows={[['Shape', cap(look.shape)], ['Centre', look.centre ? look.centre.join(', ') : 'None'], ['Area', look.area ? `${look.area} pixels` : 'None'], ['Time', `${look.ms} ms`],
          ...(truth ? [['Really in it', `${name(truth.truth)}${truth.truth_shape !== 'unknown' ? `, ${truth.truth_shape}` : ''}`], ['Kind of picture', cap(truth.kind)]] as [string, string][] : [])]} />
      </div>
    </div>
  )
}

/** Your own file, or one of the drawn pictures. */
function Bench() {
  const { busy, error, run } = useAction()
  const [shown, show] = useState<Look | VisionSample>(), [chosen, choose] = useState<number>(), [over, setOver] = useState(false)
  const [samples, setSamples] = useState<VisionSample[]>([]), [problem, setProblem] = useState<string>(), [again, setAgain] = useState(0)
  const result = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let on = true
    setProblem(undefined)
    setSamples([])
    void (async () => { // one after the other, so the page fills step by step and the PC stays free
      for (let n = 0; on && n < SAMPLES; n++) {
        const next = await call<VisionSample>(`/vision/sample/${n}`)
        if (!on) return
        setSamples((all) => [...all, next])
        if (n === 0) { show((now) => now ?? next); choose((now) => now ?? 0) }
      }
    })().catch((e: Error) => { if (on) setProblem(e.message) })
    return () => { on = false }
  }, [again])
  const judge = (file?: File) => file && run(async () => {
    if (file.size > MAX_MB * 1_000_000) throw new Error(`The picture is larger than ${MAX_MB} MB`)
    const got = await call<Look>('/vision/look', 'POST', file)
    choose(-1)
    show(got)
    result.current?.scrollIntoView?.({ block: 'nearest' })
  })
  return (
    <Panel title="What does it see?" action={<Badge tone="dim" open>Fixed rules, no AI model</Badge>}>
      <div className="space-y-5">
        <label onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); void judge(e.dataTransfer.files[0]) }}
          className={`block cursor-pointer rounded-lg border-2 border-dashed px-4 py-5 text-center transition-colors focus-within:border-accent hover:border-accent/70 ${over ? 'border-accent bg-accent/10' : 'border-line'}`}>
          <span className="block font-semibold">{busy ? 'Looking…' : 'Drop a picture here, or choose one'}</span>
          <span className="block text-dim">PNG, JPEG, BMP or WebP, {MAX_MB} MB at most. It stays on this computer and is not kept.</span>
          <input type="file" aria-label="Choose a picture" accept="image/png,image/jpeg,image/bmp,image/webp" className="sr-only" disabled={busy} onChange={(e) => { void judge(e.target.files?.[0]); e.target.value = '' }} />
        </label>
        <Problem>{error}</Problem>
        <div ref={result}>{shown ? <Verdict look={shown} truth={chosen !== undefined && chosen >= 0 ? shown as VisionSample : undefined} /> : !problem && <Loading what="Drawing a sample" lines={6} />}</div>
        <div>
          <h3 className="mb-2 font-semibold">Drawn samples <span className="font-normal text-dim">Made by code. These are not photographs</span></h3>
          <Problem retry={() => setAgain(again + 1)}>{problem}</Problem>
          <ul className="flex gap-3 overflow-x-auto px-1 pt-1 pb-3">{samples.map((s, n) => (
            <li key={n} className="w-32 shrink-0"><button type="button" aria-pressed={chosen === n} onClick={() => { choose(n); show(s) }}
              className="block w-full animate-rise overflow-hidden rounded-lg border border-line text-left transition hover:-translate-y-0.5 hover:border-accent aria-pressed:border-accent aria-pressed:ring-1 aria-pressed:ring-accent">
              <img src={s.picture!} alt="" className="aspect-4/3 w-full" />
              <span className="block px-2 py-1.5 text-xs"><span className="block truncate text-dim">{cap(s.kind)}</span><span className="flex items-center gap-1.5 font-medium"><span aria-hidden className="size-2 shrink-0 rounded-full" style={{ background: PAINT[s.category] }} />{name(s.category)}</span></span>
            </button></li>))}</ul>
        </div>
      </div>
    </Panel>
  )
}

const SETS: { id: VisionScore['set']; label: string; about: string }[] = [
  { id: 'held_out', label: 'New drawn pictures', about: 'The rules were not tuned on these.' }, { id: 'tuning', label: 'Drawn pictures used for tuning', about: 'Expect a better number here, because the rules were made with them.' },
  { id: 'own', label: 'My own pictures', about: 'The file name says what is in it, such as red_disc_01.jpg, yellow_square.png or none_1.jpg. The files are only read.' }]

export function Score({ s }: { s: VisionScore }) {
  const kinds = s.classes.map((c) => c.name), most = Math.max(1, ...kinds.map((k) => s.confusion[k][k]))
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {([['Right answers', percent(s.accuracy), `${s.right} of ${s.pictures} pictures`], ['In a wrong colour bin', String(s.wrong_bin.length), 'The mistake that matters most'], ['Said unknown', String(s.said_unknown), 'It does not guess'],
          ['Time for one', s.ms ? `${s.ms.median} ms` : 'None', s.ms ? `95% need ${s.ms.p95} ms or less` : '']] as const).map(([label, value, note], i) => (
          <div key={label} className="card"><p className="text-dim">{label}</p><p className={`font-display text-2xl font-semibold ${i === 1 && s.wrong_bin.length ? 'text-bad' : ''}`}>{value}</p><p className="text-xs text-dim">{note}</p></div>))}
      </div>
      {s.pictures < s.asked_for && <p className="text-warn">Only {s.pictures} of {s.asked_for} pictures were judged.</p>}
      <Table caption="Each answer" head={['Answer', 'Pictures', 'Precision', 'Recall', 'Wrongly said', 'Missed']} rows={s.classes.map((c) => [name(c.name), c.pictures, <span className="font-mono text-xs">{c.precision === null ? 'Never said' : percent(c.precision)}</span>,
        <span className="font-mono text-xs">{percent(c.recall)}</span>, c.false_positives, c.false_negatives])} />
      <p className="text-dim">Precision: how often this answer was right when it was given. Recall: how many of the real ones were found.</p>
      <div className="overflow-x-auto">
        <table className="text-center">
          <caption className="pb-1 text-left font-semibold">What was there, and what it said</caption>
          <thead className="text-xs text-dim"><tr><th scope="col" className="py-1 pr-3 text-left font-medium">Really there</th>{kinds.map((k) => <th key={k} scope="col" className="px-2 py-1 font-medium">{cap(k)}</th>)}</tr></thead>
          <tbody>{kinds.map((t) => <tr key={t}><th scope="row" className="py-0.5 pr-3 text-left font-medium">{cap(t)}</th>{kinds.map((k) => {
            const n = s.confusion[t][k], wrong = n > 0 && t !== k
            return <td key={k} className="p-0.5"><span className={`block min-w-11 rounded px-2 py-1.5 font-mono text-xs ${wrong ? 'bg-bad/25 font-semibold text-text ring-1 ring-bad' : n ? '' : 'text-dim'}`} style={n && !wrong ? { background: `color-mix(in srgb, var(--color-accent) ${12 + 28 * n / most}%, transparent)` } : undefined}>{n}</span></td>
          })}</tr>)}</tbody>
        </table>
      </div>
      <p>Shapes: {s.shapes.right} of {s.shapes.pictures} right, {s.shapes.wrong} wrong, {s.shapes.unknown} not sure.</p>
      <List title="Went into a wrong colour bin" tone="text-bad" items={s.wrong_bin.map((w) => `${cap(w.kind)}: ${w.color || w.truth} was called ${w.said}`)} />
      <List title="Other wrong answers" tone="text-warn" items={s.missed.slice(0, 12).map((m) => `${cap(m.kind)}: ${name(m.truth)} was called ${name(m.said).toLowerCase()}. ${m.why}`)} />
      <List title="Files left out" tone="text-warn" items={s.skipped ?? []} />
      <List title="Read this with the numbers" items={[s.source, ...s.notes]} />
    </div>
  )
}

function Measure() {
  const { projects } = useWork()
  const { busy, error, run } = useAction()
  const [set, setSet] = useState<VisionScore['set']>('held_out'), [folder, setFolder] = useState('tests/pictures'), [project, setProject] = useState(''), [score, setScore] = useState<VisionScore>()
  const chosen = project || projects?.find((p) => p.name === 'Microfactory')?.id || projects?.[0]?.id
  const go = () => run(async () => setScore(await call<VisionScore>('/vision/evaluate', 'POST', set === 'own' ? { pictures: set, project_id: chosen, folder, count: 200 } : { pictures: set, count: 100 })))
  return (
    <Panel title="How good is it?" action={<button type="button" className="btn-main" disabled={busy || (set === 'own' && !chosen)} onClick={go}>{busy ? 'Measuring…' : 'Measure now'}</button>}>
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Pictures"><select value={set} disabled={busy} onChange={(e) => { setSet(e.target.value as VisionScore['set']); setScore(undefined) }}>{SETS.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}</select></Field>
          {set === 'own' && <>
            <Field label="Project"><select value={chosen} onChange={(e) => setProject(e.target.value)}>{projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
            <Field label="Folder in the project"><input value={folder} maxLength={200} onChange={(e) => setFolder(e.target.value)} /></Field>
          </>}
        </div>
        <p className="text-dim">{SETS.find((x) => x.id === set)!.about}</p>
        <Problem>{error}</Problem>
        {busy ? <Loading what="Judging the pictures, this takes up to 25 seconds" lines={5} /> : score ? <Score s={score} /> : <Empty>Nothing was measured yet. Real photos are still untested, so take some and measure them too.</Empty>}
      </div>
    </Panel>
  )
}

function CameraCard() {
  const listing = useAction(), taking = useAction()
  const [found, setFound] = useState<Cameras>(), [camera, setCamera] = useState(''), [look, setLook] = useState<Look>()
  const list = () => listing.run(async () => {
    const got = await call<Cameras>('/vision/cameras')
    setFound(got)
    setCamera((now) => (got.cameras.some((c) => c.id === now) ? now : got.cameras[0]?.id ?? ''))
  })
  const take = () => taking.run(async () => { setLook(undefined); setLook(await call<Look>('/vision/capture', 'POST', { camera, i_want_to_open_the_camera: true })) })
  return (
    <Panel title="Real camera" action={<Badge tone={taking.busy ? 'accent' : 'dim'} live={taking.busy} open={!taking.busy}>{taking.busy ? 'The camera is open' : 'The camera is off'}</Badge>}>
      <div className="space-y-4">
        <p>It opens only when you press the button. It stays open for about two seconds and takes one picture. The picture is shown here and kept nowhere. No agent can open it.</p>
        <div className="flex flex-wrap items-end gap-3">
          <button type="button" className="btn" disabled={listing.busy || taking.busy} onClick={list}>{listing.busy ? 'Looking…' : found ? 'List again' : 'List cameras'}</button>
          {!!found?.cameras.length && <>
            <div className="min-w-0 grow sm:max-w-sm"><Field label="Camera"><select value={camera} disabled={taking.busy} onChange={(e) => setCamera(e.target.value)}>{found.cameras.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field></div>
            <button type="button" className="btn-main" disabled={taking.busy || !camera} onClick={take}>{taking.busy ? 'Taking it…' : 'Open the camera and take one picture'}</button>
          </>}
        </div>
        <p className="text-dim">Listing the cameras opens none of them.</p>
        {found?.note && <p role="status" className="text-warn">{found.note}.</p>}
        <Problem>{listing.error}</Problem>
        <Problem>{taking.error}</Problem>
        {look && <Verdict look={look} />}
        {look?.picture && <a className="btn" href={look.picture} download="picture.jpg">Save this picture myself</a>}
      </div>
    </Panel>
  )
}

export const VisionLab = () => <div className="space-y-5"><Bench /><Measure /><CameraCard /></div>
