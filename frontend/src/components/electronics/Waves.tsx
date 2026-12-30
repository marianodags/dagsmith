import { Fragment, useId, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { Field } from '../../ui'
import { Table } from '../Table'
import { eng } from './units'

/** One line of a chart. `x` belongs to the line, so two runs with different points fit in one picture. `reduced` says which points were left out: null is none, undefined is not known. */
export type Trace = { key: string; name: string; unit: string; x: number[]; values: (number | null)[]; off?: boolean; reduced?: string | null }
type Window = [number, number]

const W = 720, H = 190, LEFT = 74, RIGHT = 12, TOP = 10, LOW = 22
// Three inks and four dashes: twelve lines before a look comes back. Never color alone.
const INK = ['stroke-accent', 'stroke-text', 'stroke-dim'], DASH = ['', '8 4', '2 3', '10 3 2 3']

/** Round steps that fit between two numbers. */
function steps(lo: number, hi: number, n: number) {
  const raw = (hi - lo) / n, ten = 10 ** Math.floor(Math.log10(raw))
  const step = ten * ([1, 2, 5].find((m) => m * ten >= raw) ?? 10)
  const first = Math.ceil(lo / step)
  return Array.from({ length: Math.max(0, Math.floor(hi / step + 1e-9) - first + 1) }, (_, i) => +((first + i) * step).toPrecision(12))
}
function decades(lo: number, hi: number) {
  const a = Math.ceil(Math.log10(lo) - 1e-9), b = Math.floor(Math.log10(hi) + 1e-9), every = Math.max(1, Math.ceil((b - a) / 8))
  return b > a ? Array.from({ length: Math.floor((b - a) / every) + 1 }, (_, i) => 10 ** (a + i * every)) : steps(lo, hi, 5)
}

/** Position of the stored point next to `at`. The x values of a run only go up or only go down. */
export function nearest(x: number[], at: number) {
  let lo = 0, hi = x.length - 1
  const up = x[hi] >= x[0]
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (x[mid] < at === up) lo = mid
    else hi = mid
  }
  return Math.abs(x[hi] - at) < Math.abs(x[lo] - at) ? hi : lo
}

/** A line only between stored points. A missing value leaves a gap. The chart cuts off what is outside the view. */
function path(t: Trace, px: (v: number) => number, py: (v: number) => number) {
  let d = '', pen = false
  t.values.forEach((v, i) => {
    if (v === null || !Number.isFinite(px(t.x[i]))) { pen = false; return }
    d += `${pen ? 'L' : 'M'}${px(t.x[i]).toFixed(1)} ${py(v).toFixed(1)}`
    pen = true
  })
  return d
}

/** What the line does between two places on the x axis. The steps may be uneven, and a missing value leaves its part out. Undefined when there is no line. */
export function stats(x: number[], values: (number | null)[], from: number, to: number) {
  let min = Infinity, max = -Infinity, width = 0, area = 0, square = 0
  for (let i = 1; i < x.length; i++) {
    const [p, q] = x[i] >= x[i - 1] ? [i - 1, i] : [i, i - 1], a = values[p], b = values[q], size = x[q] - x[p]
    if (a === null || b === null || !Number.isFinite(size) || x[q] < from || x[p] > to) continue
    const at = (v: number) => (size ? a + ((b - a) * (v - x[p])) / size : a)
    const lo = Math.max(from, x[p]), hi = Math.min(to, x[q]), l = lo === x[p] ? a : at(lo), h = hi === x[q] ? b : at(hi)
    min = Math.min(min, l, h); max = Math.max(max, l, h)
    width += hi - lo
    area += ((l + h) / 2) * (hi - lo)
    square += ((l * l + l * h + h * h) / 3) * (hi - lo) // the exact area under the square of a straight line
  }
  return width > 0 ? { min, max, pp: max - min, mean: area / width, rms: Math.sqrt(square / width) } : undefined
}

const quoted = (s: string) => `"${s.replaceAll('"', '""')}"`
/** The stored points of these lines between two places. Lines with other points get an x column of their own. */
export function csv(title: string, lines: Trace[], [from, to]: Window, xName: string, xUnit: string) {
  const groups = [...new Set(lines.map((t) => t.x))].map((x) => ({ x, mine: lines.filter((t) => t.x === x), seen: x.flatMap((v, i) => (v >= from && v <= to ? [i] : [])) }))
  const notes = groups.map(({ mine }) => `${mine.map((t) => t.name).join(' ')}: ${mine[0].reduced === undefined ? 'it is not known here if points were left out' : mine[0].reduced ? `reduced, ${mine[0].reduced}` : 'every point of the simulation'}`)
  const cells = (row: number) => groups.flatMap(({ x, mine, seen }): (number | string)[] => { const i = seen[row]; return i === undefined ? ['', ...mine.map(() => '')] : [x[i], ...mine.map((t) => t.values[i] ?? '')] })
  return [...[title, 'Simulated values, not measured on a real circuit', `${xName} from ${from} to ${to} ${xUnit}`, ...notes].map((n) => `# ${n.replace(/\s+/g, ' ')}`),
    groups.flatMap(({ mine }) => [`${xName} (${xUnit})`, ...mine.map((t) => `${t.name} (${t.unit})`)]).map(quoted).join(','),
    ...Array.from({ length: Math.max(0, ...groups.map((g) => g.seen.length)) }, (_, row) => cells(row).join(','))].join('\r\n') + '\r\n'
}

/** Gives the person a file with this text. */
export function save(name: string, text: string, type = 'text/plain') {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([text], { type }))
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

/** Numbers of the part in view. Decibels and degrees over frequency have no useful mean, so they get none. */
function Stats({ traces, view, frequency, to }: { traces: Trace[]; view: Window; frequency: boolean; to: (v: number) => number }) {
  const [open, setOpen] = useState(false)
  return (
    <details onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="font-semibold">Measurements of the part in view</summary>
      {open && <div className="mt-2 font-mono text-xs">
        <Table caption="" head={['Signal', 'Lowest', 'Highest', 'Peak to peak', ...(frequency ? [] : ['Mean', 'RMS'])]} rows={traces.map((t) => {
          const s = stats(t.x.map(to), t.values, to(view[0]), to(view[1]))
          return [t.name, ...[s?.min, s?.max, s?.pp, ...(frequency ? [] : [s?.mean, s?.rms])].map((v) => eng(v, t.unit, 5))]
        })} />
        {traces.some((t) => t.reduced !== null) && <p className="mt-1 font-sans text-sm text-dim">{traces.some((t) => t.reduced) ? 'Points were left out of this chart' : 'Points may be missing in this chart'}. The lowest and highest values are kept, but a mean and an RMS from it can be 1% off or more. The measurements of the run use every point.</p>}
      </div>}
    </details>
  )
}

const ROWS = 200
/** Every trace that shares its points stands in one table. A long one leaves points out and says so. */
function Values({ traces, view, xName, xUnit }: { traces: Trace[]; view: Window; xName: string; xUnit: string }) {
  const [open, setOpen] = useState(false)
  return (
    <details onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="font-semibold">Values as a table</summary>
      {open && [...new Set(traces.map((t) => t.x))].map((x, n) => {
        const mine = traces.filter((t) => t.x === x), seen = x.flatMap((v, i) => (v >= view[0] && v <= view[1] ? [i] : []))
        const every = Math.ceil(seen.length / ROWS)
        return (
          <div key={n} className="mt-2 max-h-80 overflow-auto font-mono text-xs" tabIndex={0} role="group" aria-label="Values, scrolls">
            <Table caption={every > 1 ? `One in every ${every} stored points. Zoom in to see all of them.` : 'Every stored point in view'} head={[xName, ...mine.map((t) => t.name)]}
              rows={seen.filter((_, i) => i % every === 0).map((i) => [eng(x[i], xUnit, 6), ...mine.map((t) => eng(t.values[i], t.unit, 6))])} />
          </div>
        )
      })}
    </details>
  )
}

/** The values at one cursor, or at both with their difference. */
function Readout({ cursors: [a, b], traces, xName, xUnit }: { cursors: (number | undefined)[]; traces: Trace[]; xName: string; xUnit: string }) {
  const one = a ?? b
  if (one === undefined || !traces.length) return <p className="font-sans text-dim">Point at the chart or use the arrow keys to read values. A click puts the cursor down. Shift moves ten points, and the keys A and B choose the cursor. Drag across the chart to zoom.</p>
  if (a === undefined || b === undefined) return (
    <ul className="flex flex-wrap gap-x-5"><li>{a === undefined ? 'B' : 'A'}: {xName} {eng(one, xUnit)}</li>{traces.map((t) => { const i = nearest(t.x, one); return <li key={t.key}>{t.name} = {eng(t.values[i], t.unit)} <span className="text-dim">at {eng(t.x[i], xUnit)}</span></li> })}</ul>
  )
  return <>
    <Table caption="" head={['At the stored point next to it', 'A', 'B', 'B - A']} rows={[[xName, eng(a, xUnit, 6), eng(b, xUnit, 6), eng(b - a, xUnit, 6)], ...traces.map((t) => {
      const [p, q] = [a, b].map((c) => t.values[nearest(t.x, c)])
      return [t.name, eng(p, t.unit), eng(q, t.unit), eng(p === null || q === null ? null : q - p, t.unit)]
    })]} />
    {xUnit === 's' && a !== b && <p>1 / (B - A) = {eng(1 / Math.abs(b - a), 'Hz')}</p>}
  </>
}

/** Lines over one x axis. Each unit has its own strip, so no axis has two meanings. `lit` marks the lines of a chosen net or part. */
export function Waves({ title, traces, xName, xUnit, frequency = false, lit = () => false }: {
  title: string; traces: Trace[]; xName: string; xUnit: string; frequency?: boolean; lit?: (t: Trace) => boolean
}) {
  const id = useId()
  const [chosen, choose] = useState<Record<string, boolean>>({}) // what the person switched. The rest follows `off`, also for lines that come later
  const [log, setLog] = useState(frequency)
  const [zoom, setZoom] = useState<Window>()
  const [cursors, setCursors] = useState<(number | undefined)[]>([]), [active, setActive] = useState(0)
  const placed = useRef([false, false]) // a cursor follows the mouse until a click or a key puts it down
  const [drag, setDrag] = useState<Window>()
  const box = useRef<SVGSVGElement>(null)

  const all = traces.flatMap((t) => t.x).filter((v) => !log || v > 0)
  const full: Window = [all.reduce((a, b) => Math.min(a, b), Infinity), all.reduce((a, b) => Math.max(a, b), -Infinity)]
  if (!(full[1] > full[0])) return <p className="text-dim">There are not enough points to draw a line.</p>
  const view: Window = zoom && zoom[0] >= full[0] && zoom[1] <= full[1] ? zoom : full
  const visible = (t: Trace) => chosen[t.key] ?? !t.off
  const shown = traces.filter((t) => visible(t) || lit(t)), units = [...new Set(shown.map((t) => t.unit))]
  const look = (t: Trace) => { const i = traces.indexOf(t); return { className: INK[i % 3], strokeDasharray: DASH[i % 4] } }
  const anyLit = shown.some(lit)

  // Positions are counted on this scale, so a log axis zooms and moves evenly.
  const to = (v: number) => (log ? Math.log10(v) : v), back = (v: number) => (log ? 10 ** v : v)
  const px = (v: number) => LEFT + ((to(v) - to(view[0])) / (to(view[1]) - to(view[0]))) * (W - LEFT - RIGHT)
  const height = units.length * (H + LOW) + TOP
  const at = (e: PointerEvent) => {
    const r = box.current!.getBoundingClientRect()
    const part = Math.min(1, Math.max(0, (((e.clientX - r.left) / (r.width || W)) * W - LEFT) / (W - LEFT - RIGHT)))
    return back(to(view[0]) + part * (to(view[1]) - to(view[0])))
  }
  const range = (lo: number, hi: number) => { // slides back inside the data, and never closes to nothing
    const a = to(full[0]), b = to(full[1]), size = Math.min(hi - lo, b - a), start = Math.min(Math.max(lo, a), b - size)
    if (size >= (b - a) * 0.999) setZoom(undefined)
    else if (size > (b - a) * 1e-5) setZoom([Math.max(full[0], back(start)), Math.min(full[1], back(start + size))])
  }
  const cursor = cursors[active], name = 'AB'[active]
  const usable = (shown[0]?.x ?? []).filter((v) => !log || v > 0).sort((a, b) => a - b)
  const put = (v: number) => setCursors((all) => [0, 1].map((i) => (i === active ? v : all[i])))
  const point = (e: PointerEvent) => put(usable[nearest(usable, at(e))])
  const scale = (by: number) => {
    const mid = to(cursor ?? back((to(view[0]) + to(view[1])) / 2)), size = (to(view[1]) - to(view[0])) * by
    range(mid - size / 2, mid + size / 2)
  }
  const key = (e: KeyboardEvent) => {
    const letter = e.ctrlKey || e.metaKey || e.altKey ? -1 : ['a', 'b'].indexOf(e.key.toLowerCase())
    if (letter >= 0) return setActive(letter)
    const far = e.shiftKey ? 10 : 1, now = cursor === undefined ? undefined : nearest(usable, cursor)
    const next = { ArrowRight: now === undefined ? nearest(usable, view[0]) : now + far, ArrowLeft: now === undefined ? nearest(usable, view[1]) : now - far, Home: 0, End: usable.length - 1 }[e.key]
    if (next === undefined) return
    e.preventDefault()
    const v = usable[Math.min(usable.length - 1, Math.max(0, next))]
    placed.current[active] = true
    put(v)
    if (v < view[0] || v > view[1]) { const half = (to(view[1]) - to(view[0])) / 2; range(to(v) - half, to(v) + half) }
  }

  return (
    <figure className="space-y-2" aria-label={title}>
      <div className="flex flex-wrap items-end gap-2">
        {frequency && <Field label={`${xName} axis`}><select value={log ? 'log' : 'linear'} onChange={(e) => { setLog(e.target.value === 'log'); setZoom(undefined) }}><option value="log">Logarithmic</option><option value="linear">Linear</option></select></Field>}
        <button type="button" className="btn" disabled={!shown.length} onClick={() => scale(0.5)}>Zoom in</button>
        <button type="button" className="btn" disabled={!zoom} onClick={() => scale(2)}>Zoom out</button>
        <button type="button" className="btn-quiet" disabled={!zoom} onClick={() => setZoom(undefined)}>Reset zoom</button>
        <span role="group" aria-label="Cursor to move" className="flex gap-1">{['A', 'B'].map((n, i) => <button key={n} type="button" className={`btn ${i === active ? 'border-accent text-accent' : ''}`} aria-pressed={i === active} onClick={() => setActive(i)}>Cursor {n}</button>)}</span>
        <button type="button" className="btn-quiet" disabled={!cursors.length} onClick={() => { setCursors([]); setActive(0); placed.current = [false, false] }}>Remove cursors</button>
        <button type="button" className="btn-quiet" disabled={!shown.length} onClick={() => save(`${title.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '').toLowerCase() || 'waveforms'}.csv`, csv(title, shown, view, xName, xUnit), 'text/csv')}>Save as CSV</button>
      </div>
      <ul aria-label="Traces" className="flex flex-wrap gap-x-4 gap-y-1">
        {traces.map((t) => (
          <li key={t.key}><label className="inline-flex cursor-pointer items-center gap-2">
            <input type="checkbox" checked={visible(t)} onChange={(e) => choose({ ...chosen, [t.key]: e.target.checked })} />
            <svg aria-hidden viewBox="0 0 32 6" className="h-1.5 w-8 shrink-0"><line x1={0} x2={32} y1={3} y2={3} strokeWidth={2} {...look(t)} /></svg>
            <span className={`font-mono text-xs ${lit(t) ? 'font-semibold text-accent' : ''}`}>{t.name}</span>
          </label></li>
        ))}
      </ul>
      {!shown.length ? <p className="text-dim">Every trace is hidden.</p> : (
        <div className="overflow-x-auto">
          <svg ref={box} viewBox={`0 0 ${W} ${height}`} tabIndex={0} role="slider" aria-label={`Cursor ${name} on ${title}`} aria-valuemin={full[0]} aria-valuemax={full[1]} aria-valuenow={cursor ?? view[0]}
            aria-valuetext={cursor === undefined ? `No cursor ${name} yet. Use the arrow keys.` : `${name}, ${xName} ${eng(cursor, xUnit)}`} aria-describedby={`${id}-read`}
            className="w-full min-w-[30rem] cursor-crosshair touch-pan-y rounded-md border border-line bg-ink font-mono text-[11px] select-none" onKeyDown={key}
            onPointerDown={(e) => { if (e.button) return; e.currentTarget.setPointerCapture?.(e.pointerId); setDrag([at(e), at(e)]) }}
            onPointerMove={(e) => { if (drag) setDrag([drag[0], at(e)]); else if (!placed.current[active]) point(e) }}
            onPointerCancel={() => setDrag(undefined)}
            onPointerUp={(e) => {
              if (drag && Math.abs(px(drag[0]) - px(drag[1])) > 8) range(to(Math.min(...drag)), to(Math.max(...drag)))
              else if (drag) { placed.current[active] = true; point(e) }
              setDrag(undefined)
            }}>
            <defs><clipPath id={`${id}-clip`}><rect x={LEFT} y={0} width={W - LEFT - RIGHT} height={height} /></clipPath></defs>
            {units.map((unit, n) => {
              const mine = shown.filter((t) => t.unit === unit), top = TOP + n * (H + LOW)
              let lo = Infinity, hi = -Infinity
              for (const t of mine) t.values.forEach((v, i) => { if (v !== null && t.x[i] >= view[0] && t.x[i] <= view[1]) { lo = Math.min(lo, v); hi = Math.max(hi, v) } })
              if (lo > hi) return <text key={unit} x={LEFT + 8} y={top + 20} className="fill-dim">No stored point in this part. Zoom out.</text>
              const pad = (hi - lo) * 0.06 || Math.abs(hi) * 0.1 || 1
              lo -= pad; hi += pad
              const py = (v: number) => top + (1 - (v - lo) / (hi - lo)) * H
              return (
                <g key={unit}>
                  {steps(lo, hi, 5).map((v) => <g key={v}><line x1={LEFT} x2={W - RIGHT} y1={py(v)} y2={py(v)} className="stroke-line" /><text x={LEFT - 6} y={py(v) + 4} textAnchor="end" className="fill-dim">{eng(v, unit)}</text></g>)}
                  {(log ? decades(...view) : steps(...view, 6)).map((v) => <g key={v}><line x1={px(v)} x2={px(v)} y1={top} y2={top + H} className="stroke-line" /><text x={px(v)} y={top + H + 15} textAnchor={px(v) > W - 50 ? 'end' : 'middle'} className="fill-dim">{eng(v, xUnit, 6)}</text></g>)}
                  <g clipPath={`url(#${id}-clip)`}>{mine.map((t) => (
                    <path key={t.key} data-trace={t.key} d={path(t, px, py)} fill="none" {...look(t)} strokeWidth={lit(t) ? 3 : 1.5} opacity={anyLit && !lit(t) ? 0.35 : 1} />
                  ))}</g>
                </g>
              )
            })}
            {drag && <rect x={Math.min(px(drag[0]), px(drag[1]))} width={Math.abs(px(drag[0]) - px(drag[1]))} y={TOP} height={height - TOP - LOW} className="fill-accent/15" />}
            {cursors.map((c, i) => c !== undefined && c >= view[0] && c <= view[1] && <Fragment key={i}><line data-cursor={'AB'[i]} x1={px(c)} x2={px(c)} y1={TOP} y2={height - LOW} className="stroke-accent" strokeWidth={i === active ? 1.5 : 1} strokeDasharray={i ? '6 4' : ''} /><text x={px(c) + (px(c) > W - 30 ? -4 : 4)} textAnchor={px(c) > W - 30 ? 'end' : 'start'} y={TOP + 10 + i * 12} className="fill-accent">{'AB'[i]}</text></Fragment>)}
          </svg>
        </div>
      )}
      <div id={`${id}-read`} role="status" className="font-mono text-xs">
        <Readout cursors={cursors} traces={shown} xName={xName} xUnit={xUnit} />
      </div>
      <Stats traces={shown} view={view} frequency={frequency} to={to} />
      <Values traces={shown} view={view} xName={xName} xUnit={xUnit} />
    </figure>
  )
}
