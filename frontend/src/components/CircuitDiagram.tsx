import { memo, useState } from 'react'
import type { Circuit } from '../api'
import { Field } from '../ui'

type Pin = { pin: string; net: string }
const ROW = 24, TRACK = 20, CHAR = 7, PAD = 12
/** What is chosen in the pictures of a circuit: "net SOIL", "part U1" or nothing. */
export type Picking = { picked: string; pick: (id: string) => void }
export const isPower = (net: string) => /^(\+|GND$|VCC$|VDD$|VSS$)/.test(net)

/** Lines of at most `max` characters. A longer word is cut, never dropped. */
function wrap(text: string, max: number) {
  const lines = ['']
  for (const word of text.split(' ').flatMap((w) => w.match(new RegExp(`.{1,${max}}`, 'g')) ?? [])) {
    const last = lines[lines.length - 1]
    if (last && last.length + 1 + word.length > max) lines.push(word)
    else lines[lines.length - 1] = last ? `${last} ${word}` : word
  }
  return lines
}

/** Pins of every part, read from the wiring list. A part that only the wiring names is kept, so no connection is lost. */
export function partsOf(circuit: Pick<Circuit, 'components' | 'wiring'>) {
  const parts = new Map(circuit.components.map((c) => [c.ref, { ref: c.ref, name: c.name, pins: [] as Pin[] }]))
  for (const { net, joins } of circuit.wiring) {
    for (const join of joins) {
      const [ref, ...pin] = join.split(' ')
      if (!parts.has(ref)) parts.set(ref, { ref, name: 'Not in the parts list', pins: [] })
      parts.get(ref)!.pins.push({ pin: pin.join(' '), net })
    }
  }
  return [...parts.values()]
}

/**
 * Two columns of parts. Power goes outward to flags, signals go inward to one upright line per net.
 * The right column sits half a row lower, so two pins never share a height and lines can cross but never lie on each other. A dot is a joint.
 */
function layout(circuit: Pick<Circuit, 'components' | 'wiring'>) {
  const parts = partsOf(circuit)
  const longest = (texts: string[]) => Math.max(0, ...texts.map((t) => t.length)) * CHAR
  const nets = circuit.wiring.map((w) => w.net), signals = nets.filter((n) => !isPower(n))
  const pinRoom = (power: boolean) => longest(parts.flatMap((p) => p.pins.filter((x) => isPower(x.net) === power).map((x) => x.pin)))
  const box = Math.max(224, pinRoom(true) + pinRoom(false) + 4 * PAD)
  const flag = longest(nets.filter(isPower)) + 3 * PAD, label = longest(signals) + 2 * PAD
  const edge = flag + box // right side of the left column
  const tracks = edge + label, right = tracks + signals.length * TRACK + label
  const track = new Map(signals.map((n, i) => [n, tracks + (i + 0.5) * TRACK]))
  const bottom = [0, ROW / 2]
  const boxes = parts.map((p) => {
    const lines = wrap(p.name, Math.floor((box - 2 * PAD) / 6.5))
    const power = p.pins.filter((x) => isPower(x.net)), signal = p.pins.filter((x) => !isPower(x.net))
    const head = Math.ceil((26 + lines.length * 14) / ROW) * ROW
    const side = bottom[0] <= bottom[1] ? 0 : 1
    const top = bottom[side], height = head + Math.max(power.length, signal.length) * ROW
    bottom[side] += height + ROW
    const at = (list: Pin[]) => list.map((x, i) => ({ ...x, y: top + head + (i + 0.5) * ROW - 4 }))
    return { ...p, lines, side, x: side ? right : flag, top, height, power: at(power), signal: at(signal) }
  })
  const ends = new Map(signals.map((n) => [n, boxes.flatMap((b) => b.signal.filter((s) => s.net === n).map((s) => s.y))]))
  return { boxes, nets, box, edge, right, track, ends, width: right + box + flag, height: Math.max(...bottom) }
}

/** The wiring as a picture. Everything in it comes from the wiring and parts lists. The wiring table next to it says the same in text. */
export const CircuitDiagram = memo(({ circuit, picked, pick }: Picking & { circuit: Pick<Circuit, 'components' | 'wiring'> }) => {
  const [zoom, setZoom] = useState(1)
  const d = layout(circuit)
  const kind = picked.slice(0, picked.indexOf(' ')), id = picked.slice(picked.indexOf(' ') + 1)
  const part = kind === 'part' ? d.boxes.find((b) => b.ref === id) : undefined
  // A chosen part lights its signal nets to the other end. Its power flags light only on itself, or the whole drawing would.
  const lit = (net: string, ref?: string) => kind === 'net' ? net === id : !!part && (ref === id || part.signal.some((s) => s.net === net))
  const fade = (on: boolean) => (picked && !on ? 'opacity-25' : '')
  const line = (on: boolean) => (on ? 'stroke-accent' : 'stroke-dim')
  const ink = (on: boolean) => (on ? 'fill-accent' : 'fill-text')
  const choose = (what: string) => ({ className: 'cursor-pointer', onClick: () => pick(what === picked ? '' : what) })
  const chosen = part ? `${part.ref} ${part.name}: ${[...part.power, ...part.signal].map((p) => `${p.pin} on ${p.net}`).join(', ') || 'no wires'}.`
    : kind === 'net' ? `${id} joins ${circuit.wiring.find((w) => w.net === id)?.joins.join(', ')}.` : 'Choose a net or a part here or in the drawing to see what it joins.'

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h3 className="font-semibold">Connection diagram</h3>
        <div className="flex flex-wrap items-end gap-2">
          <Field label="Highlight">
            <select value={picked} onChange={(e) => pick(e.target.value)}>
              <option value="">Nothing</option>
              <optgroup label="Nets">{d.nets.map((n) => <option key={n} value={`net ${n}`}>{n}</option>)}</optgroup>
              <optgroup label="Parts">{d.boxes.map((b) => <option key={b.ref} value={`part ${b.ref}`}>{b.ref}, {b.name}</option>)}</optgroup>
            </select>
          </Field>
          <button type="button" className="btn" disabled={zoom <= 0.5} onClick={() => setZoom(zoom - 0.25)}>Zoom out</button>
          <button type="button" className="btn" disabled={zoom >= 3} onClick={() => setZoom(zoom + 0.25)}>Zoom in</button>
          <button type="button" className="btn-quiet" disabled={zoom === 1} onClick={() => setZoom(1)}>Reset zoom</button>
        </div>
      </div>
      <p role="status" className="break-words text-dim">{chosen}</p>
      <div className="max-h-[75vh] overflow-auto rounded-md border border-line bg-ink p-3" tabIndex={0} role="group" aria-label="Connection diagram, scrolls">
        <svg viewBox={`-2 -2 ${d.width + 4} ${d.height}`} role="img" aria-label={`${d.boxes.length} parts and ${d.nets.length} nets. The wiring table has the same connections as text.`}
          className="mx-auto font-mono text-[11px]" style={{ width: `${zoom * 100}%`, minWidth: d.width * zoom * 0.7, maxWidth: d.width * zoom }}>
          {[...d.track].map(([net, x]) => {
            const ys = d.ends.get(net)!
            return <line key={net} {...choose(`net ${net}`)} x1={x} x2={x} y1={Math.min(...ys)} y2={Math.max(...ys)} strokeWidth={lit(net) ? 2.5 : 1.5} className={`cursor-pointer ${line(lit(net))} ${fade(lit(net))}`} />
          })}
          {d.boxes.map((b) => {
            const near = b.side ? d.right : d.edge, out = b.side ? 1 : -1 // out: the direction away from the middle
            const far = near + out * d.box
            const on = part === b
            return (
              <g key={b.ref} data-ref={b.ref}>
                <g {...choose(`part ${b.ref}`)} >
                  <g className={fade(on || b.signal.some((p) => lit(p.net)) || b.power.some((p) => lit(p.net, b.ref)))}>
                    <rect x={b.x} y={b.top} width={d.box} height={b.height} rx={4} className={`fill-raised ${on ? 'stroke-accent' : 'stroke-line'}`} strokeWidth={on ? 2 : 1} />
                    <text x={b.x + PAD} y={b.top + 17} className="fill-text text-[13px] font-semibold">{b.ref}</text>
                    {b.lines.map((t, i) => <text key={i} x={b.x + PAD} y={b.top + 32 + i * 14} className="fill-dim font-sans">{t}</text>)}
                  </g>
                </g>
                {b.signal.map((p) => {
                  const x = d.track.get(p.net)!, bright = lit(p.net, b.ref)
                  return (
                    <g key={`${p.pin} ${p.net}`} data-net={p.net} {...choose(`net ${p.net}`)}>
                      <g className={fade(bright)}>
                        <text x={near + out * 8} y={p.y + 4} textAnchor={b.side ? 'start' : 'end'} className={ink(bright)}>{p.pin}</text>
                        <line x1={near} x2={x} y1={p.y} y2={p.y} strokeWidth={bright ? 2.5 : 1.5} className={line(bright)} />
                        <circle cx={x} cy={p.y} r={3.5} className={bright ? 'fill-accent' : 'fill-dim'} />
                        <text x={near - out * 8} y={p.y - 4} textAnchor={b.side ? 'end' : 'start'} className={bright ? 'fill-accent' : 'fill-dim'}>{p.net}</text>
                      </g>
                    </g>
                  )
                })}
                {b.power.map((p) => {
                  const bright = lit(p.net, b.ref), room = p.net.length * CHAR + PAD, tip = far + out * 14
                  return (
                    <g key={`${p.pin} ${p.net}`} data-net={p.net} {...choose(`net ${p.net}`)}>
                      <g className={fade(bright)}>
                        <text x={far - out * 8} y={p.y + 4} textAnchor={b.side ? 'end' : 'start'} className={ink(bright)}>{p.pin}</text>
                        <line x1={far} x2={tip} y1={p.y} y2={p.y} strokeWidth={1.5} className={line(bright)} />
                        <rect x={b.side ? tip : tip - room} y={p.y - 9} width={room} height={18} rx={3} className={`fill-panel ${line(bright)}`} />
                        <text x={tip + (out * room) / 2} y={p.y + 4} textAnchor="middle" className={ink(bright)}>{p.net}</text>
                      </g>
                    </g>
                  )
                })}
              </g>
            )
          })}
        </svg>
      </div>
      <p className="text-xs text-dim">Drawn from the wiring list, not a schematic from KiCad. A dot joins a pin to its net. Lines that cross without a dot are not joined. Flags with the same name are joined.</p>
    </div>
  )
})
