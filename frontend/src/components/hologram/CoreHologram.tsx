import { useEffect, useRef, useState, type ReactNode } from 'react'
import { setMotion, useStill } from '../../motion'
import { drawCore, type CoreLink, type CoreNode } from './core'

const SAY = { working: 'working', waiting: 'waiting', failed: 'last run failed', idle: 'idle' }

/** A picture of facts that stand next to it as text. Without WebGL it is simply not there. */
export function CoreHologram({ nodes, links }: { nodes: CoreNode[]; links: CoreLink[] }): ReactNode {
  const host = useRef<HTMLDivElement>(null)
  const [hover, setHover] = useState('')
  const still = useStill()
  const key = JSON.stringify([nodes, links])
  useEffect(() => {
    let core: ReturnType<typeof drawCore> | undefined
    try {
      core = drawCore(host.current!, nodes, links, { hover: setHover, pick: () => { location.hash = '#/agents' } })
    } catch { /* no WebGL */ }
    return () => core?.close()
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` holds nodes and links; the poll makes equal ones anew
  }, [key, still])
  const over = nodes.find((n) => n.id === hover), busy = nodes.filter((n) => n.state === 'working')
  return (
    <div className="absolute inset-0">
      <div ref={host} className="absolute inset-0" />
      {still && <button type="button" className="btn absolute top-3 right-3 text-xs" onClick={() => setMotion(true)}>Motion is off. Turn it on</button>}
      <p aria-hidden className="pointer-events-none absolute right-4 bottom-3 text-right font-mono text-xs text-dim">
        {over ? <><span className="text-text">{over.name}</span>, {SAY[over.state]}</> : busy.length ? <span className="text-ember">{busy.map((n) => n.name).join(', ')}</span> : `${nodes.length} agents. Point at one, or drag to turn`}
      </p>
    </div>
  )
}
