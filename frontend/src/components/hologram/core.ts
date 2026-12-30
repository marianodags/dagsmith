import * as THREE from 'three'
import { familyHue } from '../Family'
import { color, openStage, type Vec } from './stage'

export type CoreState = 'working' | 'waiting' | 'failed' | 'idle'
export type CoreNode = { id: string; name: string; inner: boolean; state: CoreState }
/** `live`: the receiving agent works right now. */
export type CoreLink = { from: string; to: string; live: boolean }

const TINT: Record<CoreState, string> = { working: 'ember', waiting: 'warn', failed: 'bad', idle: 'accent' }

function glow(tint: THREE.Color, size: number, opacity: number) {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 128
  const g = canvas.getContext('2d')!, spread = g.createRadialGradient(64, 64, 0, 64, 64, 64)
  spread.addColorStop(0, '#fff'); spread.addColorStop(0.25, 'rgba(255,255,255,.45)'); spread.addColorStop(1, 'rgba(255,255,255,0)')
  g.fillStyle = spread
  g.fillRect(0, 0, 128, 128)
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(canvas), color: tint, transparent: true, opacity, blending: THREE.AdditiveBlending, depthWrite: false }))
  sprite.scale.setScalar(size)
  return sprite
}

const line = (points: THREE.Vector3[], tint: THREE.Color, opacity: number) =>
  new THREE.Line(new THREE.BufferGeometry().setFromPoints(points), new THREE.LineBasicMaterial({ color: tint, transparent: true, opacity, blending: THREE.AdditiveBlending, depthWrite: false }))

const circle = (r: number, y = 0, from = 0, to = 2 * Math.PI) => Array.from({ length: 121 }, (_, i) => {
  const a = from + (to - from) * i / 120
  return new THREE.Vector3(r * Math.cos(a), y, r * Math.sin(a))
})

/** Short marks on a circle, like the edge of a measuring dial. */
function dial(r: number, marks: number, tint: THREE.Color) {
  const points: THREE.Vector3[] = []
  for (let i = 0; i < marks; i++) {
    const a = 2 * Math.PI * i / marks, long = i % 5 ? 0.1 : 0.24
    points.push(new THREE.Vector3(r * Math.cos(a), 0, r * Math.sin(a)), new THREE.Vector3((r + long) * Math.cos(a), 0, (r + long) * Math.sin(a)))
  }
  return new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(points), new THREE.LineBasicMaterial({ color: tint, transparent: true, opacity: 0.35 }))
}

/** Dagsmith Core in the middle, the real agents around it, and lines for who hands work to whom in the latest plan. */
export function drawCore(host: HTMLElement, nodes: CoreNode[], links: CoreLink[], on: { hover: (id: string) => void; pick: (id: string) => void }) {
  const stage = openStage(host, { from: [0, 6.2, 13.5], to: [0, -0.5, 0], onHover: (id) => { on.hover(id); light(id) }, onPick: (id) => id && on.pick(id) })
  const { scene, still } = stage
  stage.controls.enablePan = false
  const busy = nodes.some((n) => n.state === 'working')
  const cool = color('accent'), hot = color('ember'), dim = color('line'), heart = busy ? hot : cool

  const core = new THREE.Group()
  const shell = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(1.25, 1)), new THREE.LineBasicMaterial({ color: heart, transparent: true, opacity: 0.8 }))
  const seed = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.OctahedronGeometry(0.62)), new THREE.LineBasicMaterial({ color: hot }))
  core.add(shell, seed, glow(heart, 6.5, 0.4), glow(hot, 2.4, 0.9))
  const rings = [[1.75, 0.5, 0.2], [1.95, -0.7, 0.9], [2.15, 1.2, -0.4]].map(([r, x, z]) => {
    const ring = new THREE.Group()
    ring.add(line(circle(r, 0, 0, Math.PI * 1.55), heart, 0.55))
    ring.rotation.set(x, 0, z)
    core.add(ring)
    return ring
  })
  scene.add(core)

  const orbits = [3.3, 5, 6.5].map((r) => line(circle(r), cool, 0.16))
  const edge = dial(7.3, 120, cool)
  edge.position.y = -0.02
  scene.add(...orbits, edge, line(circle(7.3), dim, 0.8))

  const outer = nodes.filter((n) => !n.inner), half = Math.ceil(outer.length / 2)
  const place = (n: CoreNode): Vec => {
    const group = n.inner ? nodes.filter((x) => x.inner) : outer.indexOf(n) < half ? outer.slice(0, half) : outer.slice(half)
    const r = n.inner ? 3.3 : outer.indexOf(n) < half ? 5 : 6.5
    const a = 2 * Math.PI * group.indexOf(n) / group.length + (r === 6.5 ? 0.25 : 0.6)
    return [r * Math.cos(a), 0.28 * Math.sin(3 * a), r * Math.sin(a)]
  }
  const made = new Map(nodes.map((n) => {
    const tint = n.state === 'idle' ? color(familyHue(n.id).slice(2), '') : color(TINT[n.state]), strong = n.state !== 'idle', body = new THREE.Group()
    const gem = new THREE.Mesh(new THREE.OctahedronGeometry(strong ? 0.3 : 0.2), new THREE.MeshBasicMaterial({ color: tint, transparent: true, opacity: strong ? 0.95 : 0.65 }))
    const halo = glow(tint, strong ? 2 : 1, strong ? 0.8 : 0.35)
    const touch = new THREE.Mesh(new THREE.SphereGeometry(0.5, 8, 6), new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false })) // easier to hit than the gem
    body.position.set(...place(n))
    body.userData.id = n.id
    body.add(gem, halo, touch)
    scene.add(body)
    return [n.id, { body, gem, halo, n }]
  }))

  const flows = links.filter((l) => made.has(l.from) && made.has(l.to)).map((l) => {
    const a = made.get(l.from)!.body.position, b = made.get(l.to)!.body.position
    const curve = new THREE.QuadraticBezierCurve3(a, a.clone().add(b).multiplyScalar(0.36).setY(1.1 + a.distanceTo(b) * 0.12), b)
    const path = line(curve.getPoints(40), l.live ? hot : cool, l.live ? 0.9 : 0.22), spark = glow(l.live ? hot : cool, l.live ? 0.9 : 0.42, 0.9)
    spark.position.copy(curve.getPoint(0.5))
    spark.visible = !still
    scene.add(path, spark)
    return { l, curve, path, spark, at: Math.random() }
  })

  const dust = new THREE.BufferGeometry().setFromPoints(Array.from({ length: 260 }, () => new THREE.Vector3((Math.random() - 0.5) * 26, (Math.random() - 0.4) * 9, (Math.random() - 0.5) * 26)))
  const specks = new THREE.Points(dust, new THREE.PointsMaterial({ color: cool, size: 0.045, transparent: true, opacity: 0.5, depthWrite: false }))
  scene.add(specks)

  function light(id: string) {
    for (const { l, path } of flows) (path.material as THREE.LineBasicMaterial).opacity = l.live ? 0.9 : id && (l.from === id || l.to === id) ? 0.95 : id ? 0.08 : 0.22
    for (const x of made.values()) x.gem.scale.setScalar(x.n.id === id ? 1.7 : 1)
    stage.draw()
  }

  let time = 0
  stage.onFrame((s) => {
    if (still) return
    time += s
    const fast = busy ? 2.2 : 1
    shell.rotation.y += s * 0.25 * fast
    shell.rotation.x += s * 0.1 * fast
    seed.rotation.y -= s * 0.8 * fast
    seed.scale.setScalar(1 + 0.08 * Math.sin(time * 2.2 * fast))
    rings.forEach((r, i) => r.rotateY(s * (0.5 - 0.36 * i) * fast))
    edge.rotation.y -= s * 0.03
    specks.rotation.y += s * 0.012
    for (const { gem, halo, n } of made.values()) {
      gem.rotation.y += s * (n.state === 'working' ? 2.4 : 0.5)
      if (n.state === 'working') halo.scale.setScalar(2 + 0.5 * Math.sin(time * 5))
    }
    for (const f of flows) {
      f.at = (f.at + s * (f.l.live ? 0.55 : 0.14)) % 1
      f.curve.getPoint(f.at, f.spark.position)
    }
  })
  stage.controls.autoRotate = !still
  stage.controls.autoRotateSpeed = 0.35
  stage.play(!still)
  return { ...stage, light }
}
