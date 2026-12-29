import { useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import { span, type Point, type Scenario } from '../../pages/SimulationViews'
import { Facts, Field } from '../../ui'
import { makePart, tintPart } from './parts'
import { color, openStage, type Stage, type Vec } from './stage'

const SECONDS = 20 // a whole situation at normal speed
const SLOWER = 12 // a stretch with a pump run stays this much longer, or nobody would see it

/** What the record says about the stretch that ends at point i. `flow` is the invented pump flow in mL/min. */
export function valuesAt(s: Scenario, i: number, flow?: number) {
  const p = s.series[i]
  const before = s.series.slice(0, i).reduce((sum, x) => sum + x.pump_s, 0)
  const left = flow ? s.water_ml - (before * flow) / 60 : s.water_ml // a tank that ran empty gives no more, although the pump still runs
  return {
    ...p, stretch: p.t_s - (s.series[i - 1]?.t_s ?? 0),
    ran: p.pump_s > 0, water: p.pump_s > 0 && s.water_ml > 0 && left > 1, // 1 mL because water_ml is rounded
    end: i === s.series.length - 1 ? s.end.toLowerCase() : null,
  }
}
type Values = ReturnType<typeof valuesAt>

/** The next stretch with a pump run, or -1. */
export const nextRun = (series: Point[], i: number) => series.findIndex((p, n) => n > i && p.pump_s > 0)

/** The playing time at which each point ends. */
export function timeline(series: Point[]) {
  const weights = series.map((p) => (p.pump_s > 0 ? SLOWER : 1))
  const all = weights.reduce((a, b) => a + b, 0)
  let sum = 0
  return weights.map((w) => ((sum += w) / all) * SECONDS)
}

const pumpWords = (v: Values) => `${v.ran ? span(v.pump_s) : 'off'} in these ${span(v.stretch)}`
const reading = (v: Values) => (v.reading === null ? 'no reading' : `${v.reading}%`)

/** `at`: where the model stands. `sign`: where its name hangs. */
const PARTS: { id: string; name: string; kind: string; at: Vec; sign: Vec; size?: number; about: (v: Values) => string }[] = [
  { id: 'tank', name: 'Tank', kind: 'tank', at: [-5, 0, 0], sign: [-5, -0.3, 0.8], about: () => 'The water tank. This is only a symbol: the level was not recorded, so none is shown.' },
  { id: 'pump', name: 'Pump', kind: 'motor', at: [-1.6, 0, 0], sign: [-1.6, -0.3, 0.8], about: (v) => `The pump ${v.ran ? 'ran' : 'was'} ${pumpWords(v)}.${v.ran && !v.water ? ' No water moved.' : ''}` },
  { id: 'pot', name: 'Pot', kind: 'pot', at: [2, 0, 0], sign: [2, -0.3, 0.8], about: (v) => `The pot with invented soil. Water in the soil: ${v.moisture}%. The column inside shows it.` },
  { id: 'probe', name: 'Probe', kind: 'sensor', at: [2.45, 0.55, 0.4], sign: [2.9, 2.6, 0.4], size: 0.7, about: (v) => `The soil probe. ${v.reading === null ? 'There is no reading the firmware can trust.' : `It says ${v.reading}%. It follows the water in the soil with a delay.`}` },
  { id: 'controller', name: 'Controller', kind: 'controller', at: [-0.2, 0, 2.9], sign: [-0.2, -0.3, 3.9], about: (v) => `The board that runs the firmware logic. Its state was recorded only at the end${v.end ? `: ${v.end}` : ''}.` },
  { id: 'display', name: 'Display', kind: 'display', at: [4.9, 0, 0], sign: [4.9, -0.3, 0.8], about: () => 'The small display. What it showed was not recorded.' },
]

/** From the tank, once around the pump's rotor, to the soil. */
const TUBE: Vec[] = [[-4.6, 0.2, 0.2], [-4.6, 1.9, 0.2], [-3.4, 2.8, 0.3], [-2.1, 2, 0.41], [-2.2, 0.9, 0.41], [-1.6, 0.3, 0.41], [-1, 0.9, 0.41], [-1.1, 2, 0.41], [-0.4, 2.9, 0.3], [0.8, 2.9, 0.2], [1.5, 1.2, 0.2]]
const DROPS = 14

type Paint = (v: Values, playing: boolean, look: string) => void

/** Fills the stage once. The function it returns shows one point of the record. */
export function build(stage: Stage, host: HTMLElement, signs: Map<string, HTMLElement>): Paint {
  const { scene, camera } = stage
  const accent = color('accent'), warn = color('warn'), bad = color('bad'), text = color('text')
  const glow = (tone: THREE.Color, opacity: number) => new THREE.MeshBasicMaterial({ color: tone, transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending })

  const grid = new THREE.GridHelper(24, 24, accent, accent)
  Object.assign(grid.material, { transparent: true, opacity: 0.18, depthWrite: false })
  scene.add(grid)

  const models = new Map(PARTS.map((p) => {
    const model = makePart(p.kind, accent)
    model.position.set(...p.at)
    model.scale.setScalar(p.size ?? 1)
    model.userData.id = p.id
    scene.add(model)
    return [p.id, model]
  }))
  const level = models.get('tank')!.getObjectByName('water')
  if (level) level.visible = false // never recorded
  const rotor = models.get('pump')!.getObjectByName('rotor')
  const soil = models.get('pot')!.getObjectByName('soil') as THREE.Mesh | undefined
  const column = new THREE.Mesh(new THREE.CylinderGeometry(0.6, 0.6, 1, 32).translate(0, 0.5, 0), glow(accent, 0.35))
  models.get('pot')!.add(column)

  const curve = new THREE.CatmullRomCurve3(TUBE.map((p) => new THREE.Vector3(...p)))
  scene.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 160, 0.08, 10), glow(accent, 0.2)))
  const drops = new THREE.Group()
  for (let n = 0; n < DROPS; n++) drops.add(new THREE.Mesh(new THREE.SphereGeometry(0.1, 12, 8), glow(accent, 0.9)))
  scene.add(drops)
  let way = 0, turning = false
  const placeDrops = () => drops.children.forEach((d, n) => curve.getPointAt((n / DROPS + way) % 1, d.position))
  placeDrops()

  const spot = new THREE.Vector3()
  stage.onFrame((seconds) => {
    if (turning) {
      if (rotor) rotor.rotation.z -= seconds * 6
      way = (way + seconds * 0.2) % 1
      placeDrops()
    }
    camera.updateMatrixWorld()
    for (const p of PARTS) {
      spot.set(...p.sign).project(camera)
      const sign = signs.get(p.id)
      if (sign) sign.style.transform = `translate(${((spot.x + 1) / 2) * host.clientWidth}px, ${((1 - spot.y) / 2) * host.clientHeight}px) translate(-50%, -50%)`
    }
  })

  return (v, playing, look) => {
    for (const [id, model] of models) {
      const tone = id === 'pump' && v.ran ? warn : id === 'probe' && v.reading === null ? bad : id === look ? text : accent
      tintPart(model, tone, id === look ? 1.6 : 1)
    }
    const wet = warn.clone().lerp(accent, v.moisture / 100)
    if (soil) (soil.material as THREE.MeshBasicMaterial).color.copy(wet)
    column.material.color.copy(wet)
    column.scale.y = Math.max(v.moisture / 100, 0.001)
    drops.visible = v.water
    turning = playing && v.ran
    stage.play(playing)
  }
}

const CORNERS = ['top-0 left-0 border-t border-l', 'top-0 right-0 border-t border-r', 'bottom-0 left-0 border-b border-l', 'right-0 bottom-0 border-r border-b']

/** Plays one recorded situation in 3D. Give it the situation's id as `key`, so another situation starts from the beginning. */
export default function SimulationHologram({ s, flow }: { s: Scenario; flow?: number }) {
  const [point, setPoint] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [chosen, setChosen] = useState('')
  const [hovered, setHovered] = useState('')
  const [flat, setFlat] = useState(false)
  const host = useRef<HTMLDivElement>(null), signs = useRef(new Map<string, HTMLElement>())
  const stage = useRef<Stage>(null), paint = useRef<Paint>(null)

  const last = s.series.length - 1, i = Math.min(point, last)
  const ends = useMemo(() => timeline(s.series), [s])
  const v = valuesAt(s, i, flow), look = hovered || chosen, next = nextRun(s.series, i)
  const go = (n: number) => { setPlaying(false); setPoint(n) }

  useEffect(() => {
    const box = host.current!
    const back = Math.max(1, (1.55 * box.clientHeight) / box.clientWidth || 1) // a narrow box needs more distance to show the whole row
    let open: Stage
    try {
      open = openStage(box, { from: [0, 7 * back, 13.5 * back], to: [0, 1.9, 0.5], onPick: setChosen, onHover: setHovered })
    } catch {
      setFlat(true)
      return
    }
    stage.current = open
    paint.current = build(open, box, signs.current)
    return () => { stage.current = paint.current = null; open.close() }
  }, [])

  useEffect(() => { paint.current?.(valuesAt(s, i, flow), playing, look) }, [s, i, flow, playing, look])

  useEffect(() => {
    if (!playing) return
    const start = performance.now(), from = i ? ends[i - 1] : 0
    const timer = setInterval(() => { // 4 times a second: the text stays readable, and the 3D picture moves on its own clock
      const now = from + ((performance.now() - start) / 1000) * speed
      const n = ends.findIndex((end) => end > now)
      setPoint(n < 0 ? last : n)
      if (n < 0) setPlaying(false)
    }, 250)
    return () => clearInterval(timer)
  }, [playing, speed, ends, last]) // not i: this effect moves it, and every jump by hand stops first

  const part = PARTS.find((p) => p.id === look)
  const hud = flat ? '' : 'pointer-events-none absolute top-3 w-60 max-w-[45%] rounded bg-ink/70 px-2 py-1'
  return (
    <section aria-label="3D replay" className="max-w-4xl space-y-3 rounded border border-line bg-ink p-3">
      <div className={flat ? 'space-y-3' : 'relative h-[26rem] overflow-hidden'} onPointerLeave={() => setHovered('')}>
        {flat ? <p className="text-warn">3D is not available in this browser. The controls and values below still work.</p> : <>
          <div ref={host} className="absolute inset-0" />
          <div aria-hidden className="pointer-events-none">
            {CORNERS.map((c) => <span key={c} className={`absolute size-5 border-accent/70 ${c}`} />)}
            {PARTS.map((p) => (
              <span key={p.id} ref={(e) => { if (e) signs.current.set(p.id, e); else signs.current.delete(p.id) }}
                className={`absolute top-0 left-0 rounded bg-ink/70 px-1 font-mono text-xs whitespace-nowrap ${p.id === 'probe' && v.reading === null ? 'text-bad' : p.id === look ? 'text-text' : 'text-accent'}`}>
                {p.name}{p.id === 'probe' ? `: ${reading(v)}` : p.id === 'pot' ? `: ${v.moisture}%` : ''}
              </span>
            ))}
          </div>
        </>}
        <div className={`${hud} left-3`}>
          <Facts mono rows={[
            ['Time', `${span(v.t_s)} of ${span(s.series[last].t_s)}`],
            ['Soil water, invented', `${v.moisture}%`],
            ['Sensor says', <span className={v.reading === null ? 'text-bad' : ''}>{reading(v)}</span>],
            ['Pump', <span className={v.ran ? 'text-warn' : ''}>{pumpWords(v)}{v.ran && !v.water && ', but no water moved'}</span>],
            ...(v.end ? [['It ended', v.end] as [string, string]] : []),
          ]} />
        </div>
        <div className={`${hud} right-3`}>
          {part ? <><p className="font-semibold text-accent">{part.name}</p><p>{part.about(v)}</p></> : <p className="text-dim">{flat ? 'Choose' : 'Click a model, or choose'} one under “Look at”, to read what it stands for.</p>}
        </div>
      </div>

      <Field label="Time in the replay">
        <input type="range" className="border-0 px-0 accent-accent" min={0} max={last} value={i} onChange={(e) => go(Number(e.target.value))}
          aria-valuetext={`${span(v.t_s)} of ${span(s.series[last].t_s)}, pump ${pumpWords(v)}`} />
      </Field>
      <div className="flex flex-wrap items-end gap-3">
        <button type="button" className="btn-main w-20" onClick={() => { if (!playing && i === last) setPoint(0); setPlaying(!playing) }}>{playing ? 'Pause' : 'Play'}</button>
        <button type="button" className="btn" disabled={next < 0} onClick={() => go(next)}>Next pump run</button>
        {!flat && <button type="button" className="btn" onClick={() => stage.current?.reset()}>Reset view</button>}
        <div className="w-28"><Field label="Speed"><select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}><option value={0.5}>Half</option><option value={1}>Normal</option><option value={2}>Double</option></select></Field></div>
        <div className="w-40"><Field label="Look at"><select value={chosen} onChange={(e) => setChosen(e.target.value)}><option value="">Nothing</option>{PARTS.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field></div>
      </div>
      <p className="text-dim">
        This replays the recorded results of the firmware logic with invented soil. It is not a real plant, not to scale and not a circuit simulation. A moving pump means it ran at some time in that stretch, and the replay goes slower there.
      </p>
    </section>
  )
}
