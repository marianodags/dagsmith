import { useEffect, useMemo, useRef, useState } from 'react'
import { isStill } from '../../motion'
import * as THREE from 'three'
import type { Circuit } from '../../api'
import { Field } from '../../ui'
import { isPower, partsOf, type Picking } from '../CircuitDiagram'
import { makePart, tintPart } from './parts'
import { color, openStage } from './stage'

/** `kind` comes with the answer, but results made before it was added do not have it. */
type Drawn = { components: { ref: string; name: string; kind?: string }[]; wiring: Circuit['wiring'] }
type Spot = ReturnType<typeof partsOf>[number] & { kind: string; x: number; z: number }

const GAP = 3.4, RING = 4.5, WIDER = 1.4 // the picture is wider than high, so the rings are too

/** A place on the floor for every part: the controller in the middle, the others on rings around it, joined parts next to each other. */
export function arrange(circuit: Drawn): Spot[] {
  const kinds = new Map(circuit.components.map((c) => [c.ref, c.kind ?? '']))
  const rest = partsOf(circuit).map((p) => ({ ...p, kind: kinds.get(p.ref) ?? '' }))
  if (!rest.length) return []
  const most = Math.max(...rest.map((p) => p.pins.length))
  const middle = rest.find((p) => p.kind === 'controller') ?? rest.find((p) => p.pins.length === most)!
  rest.splice(rest.indexOf(middle), 1)
  const order: typeof rest = []
  for (let last = middle; rest.length; order.push(last)) {
    const near = rest.findIndex((p) => p.pins.some((a) => !isPower(a.net) && last.pins.some((b) => b.net === a.net)))
    last = rest.splice(Math.max(0, near), 1)[0]
  }
  const spots: Spot[] = [{ ...middle, x: 0, z: 0 }]
  for (let ring = 1; order.length; ring++) {
    const room = Math.floor(Math.PI / Math.asin(GAP / 2 / (RING + (ring - 1) * 4)))
    const now = order.splice(0, order.length <= 14 ? 14 : room) // up to 14 read better on one wide ring than on two
    const radius = Math.max(RING + (ring - 1) * 4, now.length > 1 ? GAP / 2 / Math.sin(Math.PI / now.length) : 0)
    now.forEach((p, i) => {
      const angle = (2 * Math.PI * (i + ring / 2)) / now.length
      spots.push({ ...p, x: Math.sin(angle) * radius * WIDER, z: Math.cos(angle) * radius })
    })
  }
  return spots
}

/** The pins of one net as a line that goes from each pin to the nearest one left, in an arch between them. */
function curveOf(pins: THREE.Vector3[]) {
  const left = [...pins].sort((a, b) => b.lengthSq() - a.lengthSq())
  let last = left.shift()!
  const points = [last]
  while (left.length) {
    const next = left.reduce((a, b) => (b.distanceToSquared(last) < a.distanceToSquared(last) ? b : a))
    left.splice(left.indexOf(next), 1)
    const top = last.clone().add(next).multiplyScalar(0.5)
    top.y = 0.4 + last.distanceTo(next) * 0.22
    points.push(top, next)
    last = next
  }
  return new THREE.CatmullRomCurve3(points)
}

const unseen = () => {} // stands in for raycast: this cannot be clicked

/** Builds the scene once. `show` changes only colors, lights and the camera. Throws when there is no WebGL. */
function build(host: HTMLElement, spots: Spot[], labels: Map<string, HTMLElement>, onPick: (id: string) => void, onHover: (id: string) => void) {
  const reach = Math.max(1, ...spots.map((s) => Math.abs(s.z)))
  const far = 6 + reach * 2.2
  const stage = openStage(host, { from: [0, far * 0.65, far * 0.76], onPick, onHover })
  const { scene, camera, controls } = stage
  controls.maxPolarAngle = 1.5 // stay above the floor
  const accent = color('accent'), dim = color('dim')

  const cells = Math.ceil(reach * WIDER + 4)
  const grid = new THREE.GridHelper(cells * 2, cells, accent, color('line'))
  grid.material.transparent = true
  grid.material.opacity = 0.6
  scene.add(grid)

  const at = new Map<string, THREE.Vector3[]>() // net -> its pins
  const parts = spots.map((s) => {
    const holder = new THREE.Group(), model = makePart(s.kind, accent)
    const box = new THREE.Box3().setFromObject(model), size = box.getSize(new THREE.Vector3()), center = box.getCenter(new THREE.Vector3())
    model.traverse((o) => { o.raycast = unseen })
    // One plain box takes the clicks: cheaper than the model, and its gaps can be clicked too.
    const hit = new THREE.Mesh(new THREE.BoxGeometry(Math.max(1.4, size.x), Math.max(1, size.y), Math.max(1.4, size.z)).translate(center.x, center.y, center.z))
    hit.visible = false
    const base = new THREE.Mesh(new THREE.RingGeometry(1.42, 1.47, 48).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: accent, transparent: true, depthWrite: false }))
    base.position.y = 0.02
    base.raycast = unseen
    holder.add(model, hit, base)
    holder.position.set(s.x, 0, s.z)
    holder.userData.id = `part ${s.ref}`
    scene.add(holder)
    s.pins.forEach((p, i) => {
      const angle = (2 * Math.PI * i) / s.pins.length
      if (!at.has(p.net)) at.set(p.net, [])
      at.get(p.net)!.push(new THREE.Vector3(s.x + Math.sin(angle) * 1.45, 0.08, s.z + Math.cos(angle) * 1.45))
    })
    return { ref: s.ref, model, base, nets: s.pins.map((p) => p.net), top: new THREE.Vector3(s.x, Math.max(0.8, box.max.y) + 0.3, s.z) }
  })

  const all = [...at.values()].flat()
  const pins = new THREE.InstancedMesh(new THREE.SphereGeometry(0.08, 8, 6), new THREE.MeshBasicMaterial({ color: accent }), all.length)
  const matrix = new THREE.Matrix4()
  all.forEach((p, i) => pins.setMatrixAt(i, matrix.setPosition(p)))
  pins.raycast = unseen
  scene.add(pins)

  const ball = new THREE.SphereGeometry(0.13, 12, 8)
  const glow = (opacity: number) => new THREE.MeshBasicMaterial({ color: accent, transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending })
  const nets = [...at].filter(([, p]) => p.length > 1).map(([net, p]) => {
    const curve = curveOf(p), steps = (p.length - 1) * 24
    const line = new THREE.Mesh(new THREE.TubeGeometry(curve, steps, 0.03, 5), glow(0.5))
    const halo = new THREE.Mesh(new THREE.TubeGeometry(curve, steps, 0.1, 6), glow(0.22)) // also the part that takes the clicks
    const dot = new THREE.Mesh(ball, new THREE.MeshBasicMaterial({ color: color('text') }))
    line.raycast = dot.raycast = unseen
    if (isPower(net)) halo.raycast = unseen // it lies over almost every part and would catch their clicks
    halo.userData.id = `net ${net}`
    scene.add(line, halo, dot)
    return { net, curve, line, halo, dot, length: curve.getLength() }
  })

  const goal = new THREE.Vector3(), step = new THREE.Vector3(), v = new THREE.Vector3()
  let easing = false, spin = false, lights = false, clock = 0, distance = far, before = ''
  const play = () => stage.play(easing || spin || lights)
  const ease = (share: number) => {
    controls.target.add(step.copy(goal).sub(controls.target).multiplyScalar(share))
    camera.position.add(step)
    v.copy(camera.position).sub(controls.target)
    const long = v.length()
    camera.position.copy(controls.target).add(v.setLength(long + (distance - long) * share))
    return step.length() + Math.abs(distance - long) * share > 0.002
  }
  controls.addEventListener('start', () => { if (easing) { easing = false; play() } }) // the hand wins
  stage.onFrame((seconds) => {
    controls.autoRotate = spin && !easing
    controls.autoRotateSpeed = 40 * seconds // three counts per picture, this makes it one turn in 90 seconds on every screen
    if (easing && seconds > 0 && !ease(1 - Math.exp(-5 * seconds))) { easing = false; play() }
    if (!lights) return
    clock += seconds
    // Back and forth, because the wiring list does not say which way anything flows.
    for (const n of nets) if (n.dot.visible) n.curve.getPointAt(1 - Math.abs(((clock * 4) / n.length) % 2 - 1), n.dot.position)
  })
  // After the picture, so the labels use the same camera as the picture.
  scene.onAfterRender = () => {
    const w = host.clientWidth / 2, h = host.clientHeight / 2
    for (const p of parts) {
      const label = labels.get(p.ref)
      if (!label) continue
      v.copy(p.top).project(camera)
      label.style.visibility = v.z < 1 ? 'visible' : 'hidden'
      label.style.transform = `translate(${w + v.x * w}px, ${h - v.y * h}px) translate(-50%, -100%)`
    }
  }

  return {
    stage,
    reset: () => { easing = false; play(); stage.reset() },
    show: (picked: string, hover: string, moving: boolean) => {
      const part = parts.find((p) => `part ${p.ref}` === picked)
      for (const n of nets) {
        const id = `net ${n.net}`, power = isPower(n.net), mine = !!part?.nets.includes(n.net)
        const on = id === picked || (mine && !power)
        n.line.material.color.copy(power && !on ? dim : accent)
        n.line.material.opacity = on ? 1 : mine ? 0.45 : (power ? 0.14 : 0.5) * (picked ? 0.35 : 1)
        n.halo.visible = on || id === hover
        n.dot.visible = on && (moving || !stage.still)
        if (n.dot.visible && !moving) n.curve.getPointAt(1 - Math.abs(((clock * 4) / n.length) % 2 - 1), n.dot.position)
      }
      for (const p of parts) {
        const id = `part ${p.ref}`, on = joined(picked, p.ref, p.nets, part?.nets)
        const strength = id === picked ? 1.6 : id === hover ? 1.4 : on ? 1 : 0.25
        tintPart(p.model, on || id === hover ? accent : dim, strength)
        p.base.material.opacity = Math.min(1, strength * 0.6)
      }
      if (picked !== before) {
        before = picked
        goal.copy(part ? part.top : v.set(0, 0, 0))
        distance = part ? 10 : far
        if (stage.still) ease(1)
        else easing = true
      }
      spin = moving && !picked
      lights = moving && !!picked
      play()
    },
  }
}

/** Whether a part stays bright for what is chosen. A chosen part keeps those on its signal nets bright. Power joins everything, so it does not count. */
const joined = (picked: string, ref: string, nets: string[], chosen?: string[]) =>
  !picked || picked === `part ${ref}` || (chosen ? chosen.some((n) => !isPower(n) && nets.includes(n)) : nets.some((n) => picked === `net ${n}`))

/** The circuit as 3D symbols. Every part and line comes from the parts and wiring lists. The words next to it say the same. */
export function CircuitHologram({ circuit, picked: wanted, pick }: Picking & { circuit: Drawn }) {
  // The page loads its data again and again. Only new content may rebuild the scene, or the view would jump back.
  const key = JSON.stringify([circuit.components, circuit.wiring])
  const spots = useMemo(() => arrange(circuit), [key])
  const [hover, setHover] = useState('')
  const [moving, setMoving] = useState(() => !isStill()) // then it moves only after Play
  const [view, setView] = useState<ReturnType<typeof build> | null>() // null: no WebGL here
  const host = useRef<HTMLDivElement>(null), hud = useRef<HTMLDivElement>(null), select = useRef<HTMLSelectElement>(null)
  const labels = useRef(new Map<string, HTMLElement>())

  const nets = [...new Set(circuit.wiring.map((w) => w.net))]
  const part = spots.find((s) => `part ${s.ref}` === wanted), net = nets.find((n) => `net ${n}` === wanted)
  const picked = part || net !== undefined ? wanted : '' // a new version may not have it any more
  const joins = circuit.wiring.filter((w) => w.net === net).flatMap((w) => w.joins)

  const toggle = useRef(pick) // the scene is built once, so it asks for the newest choice
  toggle.current = (id) => pick(id === picked ? '' : id)

  useEffect(() => {
    let made: ReturnType<typeof build>
    try {
      made = build(host.current!, spots, labels.current, (id) => toggle.current(id), setHover)
    } catch {
      setView(null)
      return
    }
    setView(made)
    return made.stage.close
  }, [spots])
  useEffect(() => { view?.show(picked, hover, moving) }, [view, picked, hover, moving])

  const choose = (id: string) => { // the pressed button goes away, so the keyboard needs a new place
    pick(id)
    ;(id ? hud : select).current?.focus()
  }
  const about = part || net !== undefined
  const status = part ? `${part.ref} is ${part.name}. ${part.pins.map((p) => `Pin ${p.pin} on net ${p.net}`).join(', ') || 'It has no wires'}.`
    : net !== undefined ? `Net ${net} connects ${joins.join(', ')}.` : 'Nothing is chosen. Choose a part or a net here, or click one in the picture.'

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h3 className="font-semibold">Circuit hologram</h3>
        <div className="flex flex-wrap items-end gap-2">
          <Field label="Show in 3D">
            <select ref={select} value={picked} onChange={(e) => pick(e.target.value)}>
              <option value="">Everything</option>
              <optgroup label="Parts">{spots.map((s) => <option key={s.ref} value={`part ${s.ref}`}>{s.ref}, {s.name}</option>)}</optgroup>
              <optgroup label="Nets">{nets.map((n) => <option key={n} value={`net ${n}`}>{n}</option>)}</optgroup>
            </select>
          </Field>
          {view && <button type="button" className="btn" onClick={() => setMoving(!moving)}>{moving ? 'Pause' : 'Play'}</button>}
          {view && <button type="button" className="btn" onClick={view.reset}>Reset view</button>}
        </div>
      </div>
      <p role="status" className={about ? 'break-words text-dim' : 'sr-only'}>{status}</p>
      {view === null ? <p>3D is not available in this browser. The diagram and the wiring table below show the same connections.</p> : (
        <div className="relative h-[clamp(20rem,52dvh,40rem)] overflow-hidden rounded-md border border-line bg-ink">
          <div ref={host} className="absolute inset-0" onPointerLeave={() => setHover('')} />
          <div aria-hidden className="pointer-events-none absolute inset-0 font-mono text-xs">
            {spots.map((s) => {
              const id = `part ${s.ref}`, near = id === hover || id === picked
              return (
                <span key={s.ref} ref={(el) => { if (el) labels.current.set(s.ref, el); else labels.current.delete(s.ref) }}
                  className={`invisible absolute top-0 left-0 rounded-sm border px-1.5 whitespace-nowrap ${near ? 'z-10 border-accent bg-ink text-accent' : 'border-line bg-ink/70 text-text'} ${near || joined(picked, s.ref, s.pins.map((p) => p.net), part?.pins.map((p) => p.net)) ? '' : 'opacity-30'}`}>
                  {s.ref}
                </span>
              )
            })}
            {['top-2 left-2 border-t border-l', 'top-2 right-2 border-t border-r', 'bottom-2 left-2 border-b border-l', 'right-2 bottom-2 border-r border-b'].map((c) => <span key={c} className={`absolute size-5 border-accent/60 ${c}`} />)}
            <span className="absolute bottom-4 left-5 text-dim">{hover || 'Drag to turn, click to choose, then the wheel zooms'}</span>
          </div>
          {picked && (
            <div ref={hud} tabIndex={-1} role="group" aria-label="Chosen in 3D" className="absolute top-4 right-4 z-20 max-h-[calc(100%-2rem)] w-52 overflow-auto rounded-sm border border-accent/50 bg-ink/90 p-3 lg:w-64">
              <div className="flex items-start justify-between gap-2">
                <p className="min-w-0 font-mono font-semibold break-words text-accent">{part?.ref ?? net}</p>
                <button type="button" className="text-dim hover:text-text" aria-label="Choose nothing in 3D" onClick={() => choose('')}>×</button>
              </div>
              <p className="label">{part ? part.name : `Net, ${joins.length} ${joins.length === 1 ? 'pin' : 'pins'}`}</p>
              <ul className="mt-2 divide-y divide-line border-t border-line font-mono text-xs">
                {part ? part.pins.map((p, i) => (
                  <li key={i} className="flex justify-between gap-2 py-1"><span className="min-w-0 break-words">{p.pin}</span><button type="button" className="link min-w-0 text-right break-words" aria-label={`Show net ${p.net}`} onClick={() => choose(`net ${p.net}`)}>{p.net}</button></li>
                )) : joins.map((j, i) => {
                  const [ref, ...pin] = j.split(' ')
                  return <li key={i} className="flex justify-between gap-2 py-1"><button type="button" className="link" aria-label={`Show part ${ref}`} onClick={() => choose(`part ${ref}`)}>{ref}</button><span className="min-w-0 text-right break-words">{pin.join(' ')}</span></li>
                })}
              </ul>
            </div>
          )}
        </div>
      )}
      <p className="text-xs text-dim">Symbols, not to scale and not the real placement, drawn from the wiring list.{view && ' Moving lights only show which pins are joined, not measured current.'}</p>
    </div>
  )
}
