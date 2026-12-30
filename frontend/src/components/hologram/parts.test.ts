import * as THREE from 'three'
import { expect, test } from 'vitest'
import { makePart, tintPart } from './parts'

const tone = new THREE.Color('white')
const WIDE: Record<string, number> = { supply: 2, controller: 3, sensor: 0.7, display: 2, motor: 2, fuse: 2, switch: 2, mosfet: 1.2, diode: 1.4, power_diode: 1.4, capacitor: 1.2, resistor: 1.4, pot: 2, tank: 2, unheard: 2 }
const materials = (group: THREE.Group) => {
  const found: THREE.MeshBasicMaterial[] = []
  group.traverse((o) => { const m = (o as THREE.Mesh).material; if (m) found.push(m as THREE.MeshBasicMaterial) })
  return found
}

test.each(Object.entries(WIDE))('%s stands on the floor, in the middle, at its size', (kind, wide) => {
  const group = makePart(kind, tone), box = new THREE.Box3().setFromObject(group)
  const size = box.getSize(new THREE.Vector3()), middle = box.getCenter(new THREE.Vector3())
  expect(group.userData.kind).toBe(kind)
  expect(box.min.y).toBeCloseTo(0)
  expect(middle.x).toBeCloseTo(0)
  expect(middle.z).toBeCloseTo(0)
  expect(Math.abs(size.x - wide)).toBeLessThan(0.15)
  expect(size.y).toBeGreaterThan(0.4)
  expect(size.y).toBeLessThan(2.6)
  expect(size.z).toBeLessThan(2.1)
  const other = new Set(materials(makePart(kind, tone)))
  expect(materials(group).some((m) => other.has(m))).toBe(false)
})

test('the moving pieces have their names', () => {
  for (const [kind, name] of [['motor', 'rotor'], ['pot', 'soil'], ['tank', 'water'], ['display', 'screen']]) {
    expect(makePart(kind, tone).getObjectByName(name), name).toBeInstanceOf(THREE.Mesh)
  }
})

test('the scale of the water is its height, up to the rim', () => {
  const tank = makePart('tank', tone), water = tank.getObjectByName('water') as THREE.Mesh
  const own = new THREE.Box3().setFromBufferAttribute(water.geometry.getAttribute('position') as THREE.BufferAttribute)
  expect([own.min.y, own.max.y]).toEqual([0, 1])
  const rim = new THREE.Box3().setFromObject(tank).max.y
  water.scale.y = tank.userData.waterHeight
  expect(new THREE.Box3().setFromObject(water).max.y).toBeCloseTo(rim)
})

test('the rotor stays in place while it turns about its own z', () => {
  const motor = makePart('motor', tone), rotor = motor.getObjectByName('rotor')!
  const middle = () => { const at = new THREE.Vector3(); motor.updateMatrixWorld(true); rotor.children.at(-1)!.getWorldPosition(at); return at.toArray() }
  const before = middle()
  rotor.rotation.z = 1
  expect(middle()).toEqual(before)
  expect(rotor.position.z).toBeGreaterThan(0)
})

test('a tint colors every piece and never drifts', () => {
  const group = makePart('controller', tone), all = materials(group), red = new THREE.Color('red')
  const first = all.map((m) => m.opacity)
  tintPart(group, red, 0.2)
  const once = all.map((m) => m.opacity)
  expect(once).toEqual(first.map((o) => o * 0.2))
  tintPart(group, red, 0.2)
  expect(all.map((m) => m.opacity)).toEqual(once)
  expect(all.every((m) => m.color.equals(red))).toBe(true)
  tintPart(group, red, 5)
  expect(Math.max(...all.map((m) => m.opacity))).toBe(1)
  tintPart(group, red, 1)
  expect(all.map((m) => m.opacity)).toEqual(first)
})
