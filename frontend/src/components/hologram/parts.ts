import * as THREE from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'

const box = (w: number, h: number, d: number) => new THREE.BoxGeometry(w, h, d)
const rod = (r: number, h: number, bottom = r, sides = r > 0.4 ? 16 : 10, open = false) => new THREE.CylinderGeometry(r, bottom, h, sides, 1, open)
const along = (axis: 'x' | 'z', rod: THREE.BufferGeometry) => axis === 'x' ? rod.rotateZ(Math.PI / 2) : rod.rotateX(Math.PI / 2)
/** Many small pieces as one, so a row of pins is one thing to draw. */
const row = (count: number, make: (i: number) => THREE.BufferGeometry) => mergeGeometries(Array.from({ length: count }, (_, i) => make(i)))

/** A glowing model of one kind of part, a symbol and not to scale, about 2 units wide, standing on y = 0. An unknown kind is a plain box. */
export function makePart(kind: string, tone: THREE.Color): THREE.Group {
  const group = new THREE.Group()
  group.userData.kind = kind
  const glow = (opacity: number) => ({ color: tone, transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending, userData: { opacity } })
  const light = <T extends THREE.Line>(line: T) => { line.raycast = () => {}; return line } // three counts a click 1 unit beside a line as a hit
  const wire = (...points: [number, number, number][]) =>
    group.add(light(new THREE.Line(new THREE.BufferGeometry().setFromPoints(points.map((p) => new THREE.Vector3(...p))), new THREE.LineBasicMaterial(glow(0.7)))))
  const add = (shape: THREE.BufferGeometry, [x, y, z]: [number, number, number], face = 0.08, to: THREE.Object3D = group) => {
    const mesh = new THREE.Mesh(shape, new THREE.MeshBasicMaterial({ ...glow(face), side: THREE.DoubleSide }))
    mesh.add(light(new THREE.LineSegments(new THREE.EdgesGeometry(shape, 20), new THREE.LineBasicMaterial(glow(0.7))))) // 20 degrees: round sides of up to 16 flats show their lines
    mesh.position.set(x, y, z)
    to.add(mesh)
    return mesh
  }
  const leads = () => add(mergeGeometries([along('x', rod(0.03, 1.4, 0.03, 8)), rod(0.03, 0.6, 0.03, 8).translate(-0.7, -0.3, 0), rod(0.03, 0.6, 0.03, 8).translate(0.7, -0.3, 0)]), [0, 0, 0], 0.2)

  switch (kind) {
    case 'supply':
      add(box(2, 0.9, 1.2), [0, 0.45, 0])
      add(row(5, (i) => box(0.06, 0.5, 0.02).translate(i * 0.15, 0, 0)), [-0.75, 0.45, 0.61], 0.3)
      add(row(2, (i) => rod(0.13, 0.25).translate(i * 0.8, 0, 0)), [-0.4, 1.02, 0], 0.3)
      add(mergeGeometries([box(0.24, 0.05, 0.02), box(0.05, 0.24, 0.02)]), [0.7, 0.6, 0.61], 0.5)
      add(box(0.24, 0.05, 0.02), [0.3, 0.6, 0.61], 0.5)
      break
    case 'controller':
      add(box(3, 0.08, 1.4), [0, 0, 0])
      add(box(0.9, 0.16, 0.95), [-0.55, 0.12, 0], 0.22)
      wire(...Array.from({ length: 12 }, (_, i): [number, number, number] => [i % 4 < 2 ? -1.4 : -1.1, 0.06, Math.floor((i + 1) / 2) * 0.18 - 0.54]))
      add(box(0.4, 0.2, 0.5), [1.4, 0.14, 0], 0.22)
      add(box(0.35, 0.08, 0.35), [0.5, 0.08, 0], 0.22)
      add(row(2, (i) => box(0.16, 0.08, 0.16).translate(0, 0, i * 0.8)), [1.02, 0.08, -0.4], 0.22)
      add(row(30, (i) => box(0.06, 0.4, 0.06).translate((i % 15) * 0.18, 0, i < 15 ? -0.6 : 0.6)), [-1.26, -0.16, 0], 0.2)
      break
    case 'sensor': {
      const blade = new THREE.Shape([[0, 0], [0.28, 0.35], [0.28, 1.6], [-0.28, 1.6], [-0.28, 0.35]].map(([x, y]) => new THREE.Vector2(x, y)))
      add(new THREE.ExtrudeGeometry(blade, { depth: 0.06, bevelEnabled: false }), [0, 0, -0.03])
      add(box(0.34, 1.05, 0.02), [0, 0.9, 0.04], 0.2)
      add(box(0.7, 0.55, 0.08), [0, 1.87, 0], 0.15)
      add(box(0.2, 0.14, 0.06), [0, 1.78, 0.07], 0.3)
      add(box(0.4, 0.2, 0.18), [0, 2.08, 0.1], 0.3)
      break
    }
    case 'motor': {
      add(box(2, 0.7, 0.06), [0, 0, 0])
      add(along('z', rod(0.85, 0.5)), [0, 0, 0.28])
      add(along('z', rod(0.5, 0.9)), [0, 0, -0.48], 0.12)
      add(row(2, (i) => rod(0.1, 0.5).translate(i * 0.9, 0, 0)), [-0.45, 0.9, 0.28], 0.2)
      const rotor = add(along('z', rod(0.55, 0.1, 0.55, 3)), [0, 0, 0.55], 0.25)
      rotor.name = 'rotor'
      add(row(3, (i) => along('z', rod(0.17, 0.2)).translate(0.5 * Math.sin(i * Math.PI * 2 / 3), -0.5 * Math.cos(i * Math.PI * 2 / 3), 0)), [0, 0, 0], 0.3, rotor)
      add(along('z', rod(0.12, 0.24)), [0, 0, 0], 0.4, rotor)
      break
    }
    case 'fuse':
      add(box(2, 0.1, 0.7), [0, -0.4, 0])
      add(along('x', rod(0.28, 1.2)), [0, 0, 0], 0.06)
      add(row(2, (i) => along('x', rod(0.33, 0.35)).translate(i * 1.5, 0, 0)), [-0.75, 0, 0], 0.25)
      wire(...Array.from({ length: 25 }, (_, i): [number, number, number] => [i / 20 - 0.6, 0.08 * Math.sin(i * Math.PI / 4), 0]))
      break
    case 'switch':
      add(box(1.6, 0.7, 0.9), [0, 0, 0])
      add(box(2, 0.1, 1.2), [0, 0.4, 0], 0.12)
      add(box(1.2, 0.25, 0.7).rotateZ(0.22), [0, 0.5, 0], 0.3)
      add(row(2, (i) => box(0.06, 0.3, 0.3).translate(i * 0.8, 0, 0)), [-0.4, -0.5, 0], 0.2)
      break
    case 'mosfet':
      add(box(1.2, 0.75, 0.3), [0, 0, 0], 0.18)
      add(box(1.2, 1.2, 0.08), [0, 0.225, -0.19])
      add(along('z', rod(0.13, 0.09)), [0, 0.6, -0.19], 0.02)
      add(row(3, (i) => box(0.1, 0.6, 0.06).translate(i * 0.4, 0, 0)), [-0.4, -0.67, 0], 0.25)
      break
    case 'diode':
    case 'power_diode':
      leads()
      add(along('x', rod(0.24, 0.75)), [0, 0, 0], 0.12)
      add(along('x', rod(0.25, 0.12)), [0.24, 0, 0], 0.5)
      break
    case 'resistor':
      leads()
      add(along('x', rod(0.19, 0.5)), [0, 0, 0], 0.12)
      add(row(2, (i) => along('x', rod(0.25, 0.22)).translate(i * 0.7, 0, 0)), [-0.35, 0, 0], 0.12)
      add(row(3, (i) => along('x', rod(0.2, 0.07)).translate(i * 0.15, 0, 0)), [-0.15, 0, 0], 0.5)
      break
    case 'capacitor':
      add(rod(0.6, 1.4), [0, 0, 0])
      add(new THREE.CylinderGeometry(0.61, 0.61, 1.4, 8, 1, true, Math.PI / 4, 0.7), [0, 0, 0], 0.35)
      wire([-0.4, 0.71, 0], [0.4, 0.71, 0])
      wire([0, 0.71, -0.4], [0, 0.71, 0.4])
      add(row(2, (i) => rod(0.04, 0.4, 0.04, 8).translate(i * 0.5, 0, 0)), [-0.25, -0.9, 0], 0.25)
      break
    case 'display':
      add(box(2, 1.6, 0.08), [0, 0, 0])
      add(box(1.8, 1, 0.08), [0, -0.1, 0.08])
      add(new THREE.PlaneGeometry(1.6, 0.8), [0, -0.1, 0.13], 0.3).name = 'screen'
      add(row(4, (i) => box(0.06, 0.4, 0.06).translate(i * 0.2, 0, 0)), [-0.3, 0.75, -0.04], 0.3)
      break
    case 'pot':
      add(rod(0.9, 1.1, 0.65, 16, true), [0, 0.55, 0])
      add(rod(1, 0.2, 1, 16, true), [0, 1.15, 0], 0.12)
      add(new THREE.CircleGeometry(0.88, 32).rotateX(-Math.PI / 2), [0, 1.05, 0], 0.3).name = 'soil'
      add(rod(0.03, 1.2, 0.05, 8), [0, 1.65, 0], 0.3)
      add(row(6, (i) => new THREE.CircleGeometry(0.32, 12).scale(1, 0.5, 1).rotateX(-Math.PI / 2).translate(0.34, 0, 0).rotateZ(0.5).rotateY(i * 2.4).translate(0, i * 0.17, 0)), [0, 1.4, 0], 0.18)
      break
    case 'tank': {
      const height = 1.4
      add(rod(Math.SQRT2, height, Math.SQRT2, 4, true).rotateY(Math.PI / 4).scale(1, 1, 0.7), [0, height / 2, 0], 0.05)
      add(box(2, 0.04, 1.4), [0, -0.02, 0])
      add(row(4, (i) => box(0.25, 0.02, 0.02).translate(0, i * 0.28, 0)), [-0.85, 0.28, 0.7], 0.4)
      const water = add(box(1.94, 1, 1.34).translate(0, 0.5, 0), [0, 0, 0], 0.2)
      water.name = 'water'
      water.scale.y = height * 0.75
      group.userData.waterHeight = height
      break
    }
    default:
      add(box(2, 1, 1), [0, 0, 0])
  }

  const size = new THREE.Box3().setFromObject(group), middle = size.getCenter(new THREE.Vector3())
  for (const piece of group.children) piece.position.sub(new THREE.Vector3(middle.x, size.min.y, middle.z))
  return group
}

/** Changes the color and strength of a model that makePart made. strength 1 is normal, 0.2 is faded, 1.6 is chosen. */
export function tintPart(group: THREE.Group, tone: THREE.Color, strength: number) {
  group.traverse((o) => {
    const m = (o as THREE.Mesh).material as THREE.MeshBasicMaterial | undefined
    if (m?.userData.opacity === undefined) return // a label that someone else hung on the model
    m.color.copy(tone)
    m.opacity = Math.min(1, m.userData.opacity * strength)
  })
}
