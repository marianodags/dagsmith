import { useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react'
import { Photo, photoOf } from './Photo'
import type { Parsed, Part } from './types'

/** What the person chose in the picture. */
export type Pick = { part: string } | { net: string }
export const same = (a?: Pick, b?: Pick) => JSON.stringify(a) === JSON.stringify(b)

const ROW = 92, COL = 84, LEFT = 112, TOP = 22, BOX = 44, DRAWN = 120
const cut = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)

/** The first pin is at the top. All fit in a square of 44 around 0,0. */
const SYMBOL: Record<string, string> = {
  R: 'M0-22v6l7 3-14 5 14 5-14 5 14 5-7 3v12', C: 'M0-22v18M-13-4h26M-13 4h26M0 4v18', L: 'M0-22v4a5 5 0 0 1 0 9a5 5 0 0 1 0 9a5 5 0 0 1 0 9a5 5 0 0 1 0 9v4',
  V: 'M0-22v7M0 22v-7M-15 0a15 15 0 1 0 30 0a15 15 0 1 0-30 0M0-11v8M-4-7h8M-4 7h8', I: 'M0-22v7M0 22v-7M-15 0a15 15 0 1 0 30 0a15 15 0 1 0-30 0M0-9v17M-5 3l5 6 5-6', D: 'M0-22v14M-10-8h20l-10 16zM-10 8h20M0 8v14',
}
/** Parts with more pins stand in a box that names each pin. No arrow and no sign: the picture does not know the type. */
const BOXED: Record<string, string> = {
  M: 'M-8-7v14M-4-8v4M-4-2v4M-4 4v4M-4-6h10M-4 6h10M-4 0h10M-14 0h6', Q: 'M-6-8v16M-14 0h8M-6-3l11-5M-6 3l11 5', E: 'M0-12l12 12-12 12-12-12z',
}

/** Rows for the nets, ground last. The others follow the circuit away from its first source, so joined nets lie close together. */
function order(p: Parsed) {
  const names = p.nets.map((n) => n.name), seen: string[] = []
  const start = p.components.filter((c) => /^V/i.test(c.ref)).map((c) => Object.values(c.pins)[0])
  const queue = [...start, ...names]
  while (queue.length) {
    const n = queue.shift()!
    if (n === p.ground || seen.includes(n) || !names.includes(n)) continue
    seen.push(n)
    queue.unshift(...p.components.filter((c) => Object.values(c.pins).includes(n)).flatMap((c) => Object.values(c.pins)))
  }
  return names.includes(p.ground ?? '') ? [...seen, p.ground!] : seen
}

/** Where each part and each of its wires goes. A box always stands between two rails and never on one. */
export function layout(p: Parsed) {
  const rows = order(p), y = (n: string) => TOP + rows.indexOf(n) * ROW
  let right = LEFT
  const parts = p.components.map((c) => {
    const pins = Object.entries(c.pins).filter(([, n]) => rows.includes(n)), at = pins.map(([, n]) => rows.indexOf(n))
    const gap = Math.max(0, Math.min(at.length ? Math.min(...at) : 0, rows.length - 2)) // under its highest rail
    const up = pins.filter((_, i) => at[i] <= gap), down = pins.filter((_, i) => at[i] > gap)
    const wide = Math.max(BOX, 26 * Math.max(up.length, down.length)), room = Math.max(COL, wide + 34)
    const x = right + room / 2
    right += room
    const place = (list: typeof pins, edge: number) => list.map(([pin, net], i) => ({ pin, net, x: x + (i - (list.length - 1) / 2) * 26, y: y(net), edge }))
    const cy = TOP + gap * ROW + ROW / 2
    return { c, x, cy, wide, wires: [...place(up, cy - BOX / 2), ...place(down, cy + BOX / 2)], upside: pins.length === 2 && up[0]?.[0] !== pins[0][0], simple: pins.length === 2 && up.length === 1 }
  })
  return { rows, y, parts, width: right + 8, height: TOP + Math.max(0, rows.length - 1) * ROW + 40 }
}

const list = (names: string[]) => (names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names.at(-1)}` : names.join(''))
/** What touches the chosen part or net, and the same in words. Ground is not followed from a part, because nearly every part is on it. */
export function connected(p: Parsed, pick: Pick) {
  if ('net' in pick) {
    const joins = p.nets.find((n) => n.name === pick.net)?.joins ?? []
    return { nets: new Set([pick.net]), parts: new Set(joins.map((j) => j.slice(0, j.lastIndexOf('.')))), text: joins.length ? `Net ${pick.net} joins ${list(joins.map((j) => `${j.slice(0, j.lastIndexOf('.'))} pin ${j.slice(j.lastIndexOf('.') + 1)}`))}.` : `Nothing is on net ${pick.net}.` }
  }
  const pins = Object.entries(p.components.find((c) => c.ref === pick.part)?.pins ?? {}), nets = new Set(pins.map(([, n]) => n))
  const near = p.components.filter((c) => c.ref !== pick.part && Object.values(c.pins).some((n) => n !== p.ground && nets.has(n))).map((c) => c.ref)
  return { nets, parts: new Set([pick.part, ...near]), text: `Part ${pick.part}: ${list(pins.map(([pin, n]) => `pin ${pin} on net ${n}`))}. ${near.length ? `It is joined to ${list(near)}` : 'It is joined to no other part'}${nets.has(p.ground ?? '') ? ', not counting ground' : ''}.` }
}

const Choice = ({ label, about, on, near, dim, choose, over, children }: { label: string; about: string; on: boolean; near: boolean; dim: boolean; choose: () => void; over: (on: boolean) => void; children: ReactNode }) => (
  <g role="button" tabIndex={0} aria-label={label} aria-description={about} aria-pressed={on} data-near={near || undefined} opacity={dim ? 0.35 : 1} onClick={choose} onFocus={() => over(true)} onBlur={() => over(false)}
    className={`cursor-pointer ${on || near ? 'stroke-accent text-accent' : 'stroke-text text-text hover:stroke-accent'}`} strokeWidth={on ? 3 : near ? 2 : 1.5}
    onKeyDown={(e: KeyboardEvent) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); choose() } }}>{children}</g>
)

/** The netlist as a picture: one rail for each net, one box for each part. It is made from the joints only, not from a drawing. */
export function Schematic({ parsed, pick, onPick }: { parsed: Parsed; pick?: Pick; onPick: (p?: Pick) => void }) {
  const [focus, setFocus] = useState<Pick>(), [zoom, setZoom] = useState(1)
  const box = useRef<HTMLDivElement>(null), grip = useRef<[number, number]>(undefined)
  const toggle = (p: Pick) => () => { const off = same(p, pick); if (off) setFocus(undefined); onPick(off ? undefined : p) }
  const now = [focus, pick].find((p) => p && ('net' in p ? parsed.nets.some((n) => n.name === p.net) : parsed.components.some((c) => c.ref === p.part))), touch = now && connected(parsed, now)
  const words = touch && <p className="mt-2 break-words" data-connected>{touch.text}</p>
  if (parsed.components.length > DRAWN) return (
    <div className="max-h-[36rem] overflow-auto"><p className="text-dim">{parsed.components.length} parts are too many for a clear picture. Choose from the lists.</p>
      {([['Parts', parsed.components.map((c): Pick => ({ part: c.ref }))], ['Nets', parsed.nets.map((n): Pick => ({ net: n.name }))]] as const).map(([title, all]) => (
        <section key={title} className="mt-3"><h3 className="font-semibold">{title}</h3><div className="flex flex-wrap gap-x-3 font-mono text-xs">{all.map((p) => { const name = 'part' in p ? p.part : p.net; return <button key={name} type="button" aria-pressed={same(p, pick)} className={same(p, pick) ? 'font-semibold underline' : 'link'} onClick={toggle(p)}>{name}</button> })}</div></section>
      ))}{words}</div>
  )
  const { rows, y, parts, width, height } = layout(parsed)
  const state = (p: Pick, near?: boolean) => ({ about: connected(parsed, p).text, on: same(pick, p), near: !!near, dim: !!touch && !near, choose: toggle(p), over: (on: boolean) => setFocus(on ? p : undefined) })
  const size = (z: number) => setZoom(Math.min(4, Math.max(0.25, z)))
  const fit = () => { const b = box.current; if (b?.clientWidth) size(Math.min(b.clientWidth / width, 574 / height)) /* the box is at most 36rem high, with its border */ }
  const pan = (e: PointerEvent<HTMLDivElement>) => {
    const from = grip.current
    if (!from) return
    e.currentTarget.scrollBy(from[0] - e.clientX, from[1] - e.clientY)
    grip.current = [e.clientX, e.clientY]
  }
  const letGo = () => { grip.current = undefined }
  return (
    <figure>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <button type="button" className="btn" aria-label="Zoom in on the circuit" disabled={zoom >= 4} onClick={() => size(zoom * 1.25)}>Zoom in</button>
        <button type="button" className="btn" aria-label="Zoom out of the circuit" disabled={zoom <= 0.25} onClick={() => size(zoom / 1.25)}>Zoom out</button>
        <button type="button" className="btn" aria-label="Fit the circuit" onClick={fit}>Fit</button>
        <span className="font-mono text-xs text-dim">{Math.round(zoom * 100)} %</span>
      </div>
      {/* A finger and the arrow keys scroll by themselves. The mouse drags the empty paper. */}
      <div ref={box} tabIndex={0} role="group" aria-label="Circuit, scrolls" className="max-h-[36rem] cursor-grab overflow-auto rounded-md border border-line bg-ink active:cursor-grabbing"
        onPointerDown={(e) => { if (e.button || e.pointerType === 'touch' || !(e.target as Element).closest('svg') || (e.target as Element).closest('[role="button"]')) return; e.currentTarget.setPointerCapture?.(e.pointerId); grip.current = [e.clientX, e.clientY] }}
        onPointerMove={pan} onPointerUp={letGo} onPointerCancel={letGo}>
        <svg viewBox={`0 0 ${width} ${height}`} width={width * zoom} height={height * zoom} role="group" aria-label={`Connections of ${parsed.title || 'the circuit'}`} className="mx-auto max-w-none font-mono text-[11px]" fill="none">
          {rows.map((n) => {
            const ends = parts.flatMap((p) => p.wires.filter((w) => w.net === n).map((w) => w.x)), ground = n === parsed.ground
            return (
              <Choice key={n} label={`Net ${n}${ground ? ', ground' : ''}`} {...state({ net: n }, touch?.nets.has(n))}>
                <title>{n}</title>
                <path d={`M${LEFT - 14} ${y(n)}H${Math.max(LEFT, ...ends)}`} stroke="transparent" strokeWidth={16} pointerEvents="stroke" />
                <path data-net={n} d={`M${LEFT - 14} ${y(n)}H${Math.max(LEFT, ...ends)}`} />
                {ground && <path d={`M${LEFT - 6} ${y(n)}v10M${LEFT - 16} ${y(n) + 10}h20M${LEFT - 12} ${y(n) + 15}h12M${LEFT - 8} ${y(n) + 20}h4`} />}
                <text x={LEFT - 20} y={y(n) + 4} textAnchor="end" fill="currentColor" stroke="none">{cut(n, 13)}</text>
              </Choice>
            )
          })}
          {parts.map(({ c, x, cy, wide, wires, upside, simple }) => {
            const kind = c.ref[0]?.toUpperCase(), drawn = simple && SYMBOL[kind], text = x + (drawn ? 18 : wide / 2 + 3)
            return (
              <Choice key={c.ref} label={`Part ${c.ref}${c.value ? `, ${c.value}` : ''}`} {...state({ part: c.ref }, touch?.parts.has(c.ref))}>
                <title>{`${c.ref} ${c.value || c.model || ''}`}</title>
                {wires.map((w) => <g key={w.pin}><path d={`M${w.x} ${w.edge}V${w.y}`} /><circle cx={w.x} cy={w.y} r={3} fill="currentColor" stroke="none" /></g>)}
                <rect x={x - wide / 2} y={cy - BOX / 2} width={wide} height={BOX} rx={4} className={drawn ? 'fill-transparent' : 'fill-panel'} stroke={drawn ? 'none' : undefined} />
                {drawn ? <path d={drawn} transform={`translate(${x} ${cy})${upside ? ' rotate(180)' : ''}`} strokeLinejoin="round" />
                  : BOXED[kind] ? <path d={BOXED[kind]} transform={`translate(${x} ${cy})`} strokeWidth={1.5} /> : <text x={x} y={cy + 4} textAnchor="middle" fill="currentColor" stroke="none">{kind}</text>}
                {!drawn && wires.map((w) => <text key={w.pin} x={w.x + 4} y={w.edge < cy ? w.edge - 3 : w.edge + 10} fill="currentColor" stroke="none" className="text-[9px]">{cut(w.pin, 4)}</text>)}
                <text x={text} y={cy - 2} fill="currentColor" stroke="none">{cut(c.ref, 7)}</text>
                <text x={text} y={cy + 11} className="fill-dim text-[9px]" stroke="none">{cut(c.value || c.model || '', 8)}</text>
              </Choice>
            )
          })}
        </svg>
      </div>
      {words}
      <figcaption className="mt-1 text-xs text-dim">Drawn from the joints in the netlist. It is not the original schematic. A dot is a joint; lines that cross without a dot do not touch.</figcaption>
    </figure>
  )
}

const Row = ({ name, children }: { name: string; children: ReactNode }) => <div className="flex justify-between gap-4 py-1.5"><dt className="shrink-0 text-dim">{name}</dt><dd className="min-w-0 break-all text-right font-mono text-xs leading-5">{children}</dd></div>

/** The line of a part and the lines that go on with it. */
function from(netlist: string, line: number) {
  const [first, ...rest] = netlist.split('\n').slice(line - 1), end = rest.findIndex((l) => !/^\s*\+/.test(l))
  return [first, ...(end < 0 ? rest : rest.slice(0, end))].join('\n')
}

/** The facts of the chosen part or net, as they stand in the netlist. */
export function Inspector({ netlist, parsed, pick, onPick }: { netlist: string; parsed: Parsed; pick?: Pick; onPick: (p?: Pick) => void }) {
  const jump = (p: Pick, text: string) => <button type="button" className="link" onClick={() => onPick(p)}>{text}</button>
  if (!pick) return <p className="text-dim">Choose a part or a net in the picture. Its facts appear here, and its lines light up in the chart.</p>
  if ('net' in pick) {
    const joins = parsed.nets.find((n) => n.name === pick.net)?.joins ?? []
    return <><h3 className="font-semibold">Net {pick.net}{pick.net === parsed.ground && ', ground'}</h3><p className="text-dim">Joins {joins.length} {joins.length === 1 ? 'pin' : 'pins'}.</p>
      <ul className="mt-1 flex flex-wrap gap-x-4 font-mono text-xs leading-6">{joins.map((j) => <li key={j}>{jump({ part: j.slice(0, j.lastIndexOf('.')) }, j)}</li>)}</ul></>
  }
  const c: Part | undefined = parsed.components.find((x) => x.ref === pick.part)
  if (!c) return null
  const model = parsed.models?.find((m) => m.name.toLowerCase() === c.model?.toLowerCase())
  const photo = photoOf(c.ref, c.value, c.model, model?.text), kind = c.ref[0]?.toUpperCase(), symbol = SYMBOL[kind] ?? BOXED[kind]
  return (
    <>
      <h3 className="font-semibold">Part {c.ref}</h3>
      {(photo || symbol) && <div className="my-3 flex items-start gap-4">
        {photo && <Photo name={photo} />}
        {symbol && <svg role="img" aria-label="Its symbol" viewBox="-24 -24 48 48" className="size-20 shrink-0 stroke-accent" fill="none" strokeWidth={1.5} strokeLinejoin="round"><path d={symbol} /></svg>}
      </div>}
      <dl className="divide-y divide-line/60"><Row name="Kind">{c.kind}</Row>{c.value && <Row name="Value">{c.value}</Row>}{c.model && <Row name="Model">{c.model}</Row>}
        {Object.entries(c.pins).map(([pin, net]) => <Row key={pin} name={`Pin ${pin}`}>{jump({ net }, net)}</Row>)}</dl>
      <h4 className="mt-3 font-semibold">In the netlist</h4><pre className="code whitespace-pre-wrap break-all">{from(netlist, c.line)}</pre>
      {model && <><h4 className="mt-3 font-semibold">Its model</h4><pre className="code max-h-48 whitespace-pre-wrap break-all">{model.text}</pre></>}
    </>
  )
}
