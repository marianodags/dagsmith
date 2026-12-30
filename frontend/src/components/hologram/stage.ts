import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { isStill } from '../../motion'

export type Vec = [number, number, number]
export type Stage = {
  scene: THREE.Scene; camera: THREE.PerspectiveCamera; controls: OrbitControls
  /** True when you or the system ask for less motion. Then nothing may move by itself. */
  still: boolean
  /** Called before every picture with the seconds since the last one, 0.1 at most. Returns a function that ends it. */
  onFrame: (run: (seconds: number) => void) => () => void
  /** Asks for one new picture. Needed after every change, because nothing is drawn while nothing moves. */
  draw: () => void
  /** Draw all the time while true. For a running animation only. */
  play: (on: boolean) => void
  /** Puts the camera back where it started. */
  reset: () => void
  /** Frees everything in the scene, the renderer and every listener. */
  close: () => void
}

/** A color of index.css by its name there, such as "accent". */
export const color = (name: string, kind = 'color-') => new THREE.Color(getComputedStyle(document.documentElement).getPropertyValue(`--${kind}${name}`).trim() || '#42b8f5')

/**
 * A 3D picture inside `host`: turn with a drag, zoom with the wheel after a click into it, or pinch. `onPick` gets the `userData.id` of what was clicked, or '' for nothing.
 * Throws when the browser has no WebGL. The caller then shows the same facts as text.
 */
export function openStage(host: HTMLElement, { from, to = [0, 0, 0], onPick, onHover }: { from: Vec; to?: Vec; onPick?: (id: string) => void; onHover?: (id: string) => void }): Stage {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  const canvas = renderer.domElement
  const still = isStill()
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(40, 1, 0.1, 500)
  camera.position.set(...from)
  const controls = new OrbitControls(camera, canvas)
  controls.target.set(...to)
  controls.enableDamping = !still
  controls.minDistance = 2
  controls.maxDistance = 80
  controls.update()
  controls.saveState()
  canvas.setAttribute('aria-hidden', 'true') // the text and buttons next to it say the same
  canvas.style.display = 'block'
  host.append(canvas)

  const runs = new Set<(seconds: number) => void>()
  let asked = 0, last = 0, playing = false, seen = true, closed = false
  const frame = (now: number) => {
    asked = 0
    const seconds = Math.min(Math.max(now - last, 0) / 1000, 0.1) // a frame's time can lie just before `last`
    last = now
    runs.forEach((run) => run(seconds))
    const moving = controls.update()
    renderer.render(scene, camera)
    if (playing || moving) draw()
  }
  function draw() {
    if (asked || closed || !seen || document.hidden) return
    if (!playing) last = performance.now()
    asked = requestAnimationFrame(frame)
  }
  const back = () => { last = performance.now(); draw() }

  const size = new ResizeObserver(() => {
    const { clientWidth: w, clientHeight: h } = host
    if (!w || !h) return
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
    renderer.setSize(w, h)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
    draw()
  })
  size.observe(host)
  const sight = new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) back() })
  sight.observe(host)
  document.addEventListener('visibilitychange', back)
  controls.addEventListener('change', draw)

  const ray = new THREE.Raycaster(), at = new THREE.Vector2()
  const under = (e: PointerEvent) => {
    const box = canvas.getBoundingClientRect()
    at.set(((e.clientX - box.left) / box.width) * 2 - 1, 1 - ((e.clientY - box.top) / box.height) * 2)
    ray.setFromCamera(at, camera)
    for (const hit of ray.intersectObjects(scene.children)) {
      for (let o: THREE.Object3D | null = hit.object; o; o = o.parent) if (o.userData.id) return o.userData.id as string
    }
    return ''
  }
  let down = [0, 0], hovered = ''
  // The wheel scrolls the page until someone clicks into the picture.
  controls.enableZoom = false
  canvas.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; controls.enableZoom = true })
  canvas.addEventListener('pointerleave', () => { controls.enableZoom = false; if (hovered) onHover?.(hovered = '') })
  canvas.addEventListener('pointerup', (e) => { if (e.button === 0 && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 5) onPick?.(under(e)) }) // a longer way is a turn
  canvas.addEventListener('pointermove', (e) => {
    if (e.buttons) return
    const id = under(e)
    canvas.style.cursor = id ? 'pointer' : 'grab'
    if (id !== hovered) onHover?.(hovered = id)
  })

  return {
    scene, camera, controls, still, draw,
    onFrame: (run) => { runs.add(run); return () => { runs.delete(run) } },
    play: (on) => { playing = on; back() },
    reset: () => { controls.reset(); draw() },
    close: () => {
      closed = true
      cancelAnimationFrame(asked)
      size.disconnect()
      sight.disconnect()
      document.removeEventListener('visibilitychange', back)
      controls.dispose()
      scene.traverse((o) => {
        const { geometry, material } = o as THREE.Mesh
        geometry?.dispose()
        for (const m of [material].flat()) if (m) { (m as THREE.MeshBasicMaterial).map?.dispose(); m.dispose() }
      })
      renderer.dispose()
      renderer.forceContextLoss() // a browser gives only a few of these
      canvas.remove()
    },
  }
}
