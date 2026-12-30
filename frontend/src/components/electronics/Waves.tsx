import { useId, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { Field } from '../../ui'
import { Table } from '../Table'
import { eng } from './units'

/** One line of a chart. `x` belongs to the line, so two runs with different points fit in one picture. */
export type Trace = { key: string; name: string; unit: string; x: number[]; values: (number | null)[]; off?: boolean }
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

/** Lines over one x axis. Each unit has its own strip, so no axis has two meanings. `lit` marks the lines of a chosen net or part. */
export function Waves({ title, traces, xName, xUnit, frequency = false, lit = () => false }: {
  title: string; traces: Trace[]; xName: string; xUnit: string; frequency?: boolean; lit?: (t: Trace) => boolean
}) {
  const id = useId()
  const [hidden, hide] = useState(() => traces.filter((t) => t.off).map((t) => t.key))
  const [log, setLog] = useState(frequency)
  const [zoom, setZoom] = useState<Window>()
  const [cursor, setCursor] = useState<number>()
  const [drag, setDrag] = useState<Window>()
  const box = useRef<SVGSVGElement>(null)

  const all = traces.flatMap((t) => t.x).filter((v) => !log || v > 0)
  const full: Window = [all.reduce((a, b) => Math.min(a, b), Infinity), all.reduce((a, b) => Math.max(a, b), -Infinity)]
  if (!(full[1] > full[0])) return <p className="text-dim">There are not enough points to draw a line.</p>
  const view: Window = zoom && zoom[0] >= full[0] && zoom[1] <= full[1] ? zoom : full
  const shown = traces.filter((t) => !hidden.includes(t.key) || lit(t)), units = [...new Set(shown.map((t) => t.unit))]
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
  const scale = (by: number) => {
    const mid = to(cursor ?? back((to(view[0]) + to(view[1])) / 2)), size = (to(view[1]) - to(view[0])) * by
    range(mid - size / 2, mid + size / 2)
  }
  const key = (e: KeyboardEvent) => {
    const x = shown[0]?.x
    if (!x) return
    const usable = x.filter((v) => !log || v > 0).sort((a, b) => a - b), far = e.shiftKey ? 10 : 1
    const now = cursor === undefined ? undefined : nearest(usable, cursor)
    const next = { ArrowRight: (now ?? -1) + far, ArrowLeft: (now ?? usable.length) - far, Home: 0, End: usable.length - 1 }[e.key]
    if (next === undefined) return
    e.preventDefault()
    const v = usable[Math.min(usable.length - 1, Math.max(0, next))]
    setCursor(v)
    if (v < view[0] || v > view[1]) { const half = (to(view[1]) - to(view[0])) / 2; range(to(v) - half, to(v) + half) }
  }

  return (
    <figure className="space-y-2" aria-label={title}>
      <div className="flex flex-wrap items-end gap-2">
        {frequency && <Field label={`${xName} axis`}><select value={log ? 'log' : 'linear'} onChange={(e) => { setLog(e.target.value === 'log'); setZoom(undefined) }}><option value="log">Logarithmic</option><option value="linear">Linear</option></select></Field>}
        <button type="button" className="btn" disabled={!shown.length} onClick={() => scale(0.5)}>Zoom in</button>
        <button type="button" className="btn" disabled={!zoom} onClick={() => scale(2)}>Zoom out</button>
        <button type="button" className="btn-quiet" disabled={!zoom} onClick={() => setZoom(undefined)}>Reset zoom</button>
      </div>
      <ul aria-label="Traces" className="flex flex-wrap gap-x-4 gap-y-1">
        {traces.map((t) => (
          <li key={t.key}><label className="inline-flex cursor-pointer items-center gap-2">
            <input type="checkbox" checked={!hidden.includes(t.key)} onChange={(e) => hide(e.target.checked ? hidden.filter((k) => k !== t.key) : [...hidden, t.key])} />
            <svg aria-hidden viewBox="0 0 32 6" className="h-1.5 w-8 shrink-0"><line x1={0} x2={32} y1={3} y2={3} strokeWidth={2} {...look(t)} /></svg>
            <span className={`font-mono text-xs ${lit(t) ? 'font-semibold text-accent' : ''}`}>{t.name}</span>
          </label></li>
        ))}
      </ul>
      {!shown.length ? <p className="text-dim">Every trace is hidden.</p> : (
        <div className="overflow-x-auto">
          <svg ref={box} viewBox={`0 0 ${W} ${height}`} tabIndex={0} role="slider" aria-label={`Cursor on ${title}`} aria-valuemin={full[0]} aria-valuemax={full[1]} aria-valuenow={cursor ?? view[0]}
            aria-valuetext={cursor === undefined ? 'No cursor. Use the arrow keys.' : `${xName} ${eng(cursor, xUnit)}`} aria-describedby={`${id}-read`}
            className="w-full min-w-[30rem] cursor-crosshair touch-pan-y rounded-md border border-line bg-ink font-mono text-[11px] select-none" onKeyDown={key}
            onPointerDown={(e) => { if (e.button) return; e.currentTarget.setPointerCapture?.(e.pointerId); setCursor(at(e)); setDrag([at(e), at(e)]) }}
            onPointerMove={(e) => { setCursor(at(e)); if (drag) setDrag([drag[0], at(e)]) }}
            onPointerCancel={() => setDrag(undefined)}
            onPointerUp={() => {
              if (drag && Math.abs(px(drag[0]) - px(drag[1])) > 8) range(to(Math.min(...drag)), to(Math.max(...drag)))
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
            {cursor !== undefined && cursor >= view[0] && cursor <= view[1] && <line x1={px(cursor)} x2={px(cursor)} y1={TOP} y2={height - LOW} className="stroke-accent" strokeWidth={1} />}
          </svg>
        </div>
      )}
      <div id={`${id}-read`} role="status" className="font-mono text-xs">
        {cursor === undefined || !shown.length ? <p className="font-sans text-dim">Point at the chart or use the arrow keys to read values. Shift moves ten points. Drag across it to zoom.</p> : (
          <ul className="flex flex-wrap gap-x-5"><li>{xName} {eng(cursor, xUnit)}</li>{shown.map((t) => { const i = nearest(t.x, cursor); return <li key={t.key}>{t.name} = {eng(t.values[i], t.unit)} <span className="text-dim">at {eng(t.x[i], xUnit)}</span></li> })}</ul>
        )}
      </div>
      <Values traces={shown} view={view} xName={xName} xUnit={xUnit} />
    </figure>
  )
}
