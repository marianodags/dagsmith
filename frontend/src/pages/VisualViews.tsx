import { lazy, Suspense, useState } from 'react'
import { useLoad, type Artifact } from '../api'
import { CircuitDiagram } from '../components/CircuitDiagram'
import { FileViewer } from '../components/FileViewer'
import { EnclosureWorkspace } from '../components/electronics/Enclosure'
import { RunBadge } from '../components/electronics/RunView'
import type { RunLine } from '../components/electronics/types'
import { Empty, Field, Loading, Panel, Problem, when } from '../ui'
import type { Systems } from './DesignViews'
import { CalculationView, type Calculation } from './DisciplineViews'
import { SimulationView, SorterSimulationView } from './SimulationViews'
import { Source } from './Results'

const CircuitHologram = lazy(() => import('../components/hologram/CircuitHologram').then((m) => ({ default: m.CircuitHologram }))
  .catch(() => ({ default: () => <p>3D view could not load. Use the connection diagram.</p> })))

/** Draw part-to-net connections from the recorded interfaces. */
export function InterfaceDiagram({ interfaces }: { interfaces: Systems['interfaces'] }) {
  const [selected, select] = useState('')
  const parts = [...new Set(interfaces.flatMap((n) => n.ends.map((end) => end.split(' ')[0])))]
  if (!interfaces.length) return <Empty>No interfaces recorded.</Empty>
  const height = Math.max(parts.length, interfaces.length) * 44 + 24
  const py = (i: number, count: number) => 12 + (i + 0.5) * (height - 24) / count
  const shorten = (s: string) => s.length > 22 ? s.slice(0, 21) + '…' : s
  return <figure className="space-y-2">
    <Field label="Highlight interface">
      <select value={selected} onChange={(e) => select(e.target.value)}>
        <option value="">All interfaces</option>
        {interfaces.map((n) => <option key={n.net} value={n.net}>{n.net}</option>)}
      </select>
    </Field>
    <div className="max-h-[34rem] overflow-auto rounded-lg border border-line bg-ink">
      <svg viewBox={`0 0 600 ${height}`} className="block w-full min-w-[30rem]" role="img" aria-label="Recorded parts and interfaces">
        {interfaces.flatMap((n, i) => [...new Set(n.ends.map((end) => end.split(' ')[0]))].map((part) =>
          <path key={`${n.net}-${part}`} d={`M220 ${py(parts.indexOf(part), parts.length)} C295 ${py(parts.indexOf(part), parts.length)} 305 ${py(i, interfaces.length)} 380 ${py(i, interfaces.length)}`}
            className={selected && selected !== n.net ? 'stroke-line' : 'stroke-accent'} strokeWidth={selected === n.net ? 3 : 1.5} fill="none" />))}
        {parts.map((part, i) => <g key={part}>
          <rect x={8} y={py(i, parts.length) - 15} width={212} height={30} rx={5} className="fill-panel stroke-line" />
          <text x={20} y={py(i, parts.length) + 4} className="fill-text text-[12px]">{shorten(part)}</text>
        </g>)}
        {interfaces.map((n, i) => <g key={n.net}>
          <rect x={380} y={py(i, interfaces.length) - 15} width={212} height={30} rx={5} className={selected === n.net ? 'fill-panel stroke-accent' : 'fill-panel stroke-line'} />
          <text x={392} y={py(i, interfaces.length) + 4} className="fill-text text-[12px]">{shorten(n.net)}</text>
        </g>)}
      </svg>
    </div>
    <figcaption className="text-xs text-dim">{selected
      ? `${selected} joins ${interfaces.find((n) => n.net === selected)?.ends.join(', ')}.`
      : 'Parts and nets from the recorded interfaces. Lines show membership, not physical placement.'}</figcaption>
  </figure>
}

export function BuildView({ project, artifacts }: { project: string; artifacts: Artifact[] }) {
  const circuit = artifacts.find((a) => a.type === 'CircuitDesign')
  const systems = artifacts.find((a) => a.type === 'SystemsReport')
  const [picked, pick] = useState('')
  const [solid, showSolid] = useState(false)
  return <div className="space-y-4">
    {systems && <Panel title="System interfaces"><InterfaceDiagram key={systems.id} interfaces={systems.content.interfaces} />
      <Source a={systems} /></Panel>}
    {circuit && <Panel title="Circuit connections"><div className="space-y-3">
      <CircuitDiagram circuit={circuit.content} picked={picked} pick={pick} />
      <button type="button" className="btn" aria-expanded={solid} onClick={() => showSolid(!solid)}>{solid ? 'Close 3D view' : 'Open 3D view'}</button>
      {solid && <Suspense fallback={<Loading what="Loading 3D view" />}><CircuitHologram circuit={circuit.content} picked={picked} pick={pick} /></Suspense>}
      <Source a={circuit} /><a className="link" href={`#/workspace/${encodeURIComponent(project)}/${encodeURIComponent(circuit.id)}`}>Open circuit result</a>
    </div></Panel>}
    {!systems && !circuit && <Empty>No system interfaces or circuit recorded for the latest plan.</Empty>}
  </div>
}

export function SimulateView({ project, artifacts }: { project: string; artifacts: Artifact[] }) {
  const simulation = artifacts.find((a) => a.type === 'SimulationReport')
  const runs = useLoad<RunLine[]>(`/electronics/runs?project_id=${encodeURIComponent(project)}&limit=50`)
  return <div className="space-y-4">
    {simulation ? <Panel title="Recorded simulation"><div className="space-y-3">
      {simulation.content.family ? <SorterSimulationView c={simulation.content} /> : <SimulationView c={simulation.content} />}
      <Source a={simulation} />
    </div></Panel> : <Empty>No simulation report for the latest plan.</Empty>}
    <Panel title="Project circuit runs">
      <Problem retry={runs.reload}>{runs.error}</Problem>
      {!runs.data ? !runs.error && <Loading what="Loading circuit runs" /> : !runs.data.length ? <Empty>No circuit runs linked to this project.</Empty> : (
        <ul className="divide-y divide-line">{runs.data.map((r) => <li key={r.id} className="flex flex-wrap items-center gap-3 py-2">
          <a className="link" href={`#/electronics/results/${encodeURIComponent(r.id)}`}>{r.name}</a>
          <RunBadge status={r.status} /><span className="text-xs text-dim">{r.simulator} · {when(r.at)}</span>
        </li>)}</ul>
      )}
      <a className="link mt-3 inline-block" href="#/electronics/studio">Open Embedded Studio</a>
      {runs.data?.length === 50 && <p className="text-dim">Showing the newest 50 runs.</p>}
    </Panel>
  </div>
}

const code = (path: string) => /\.(py|cpp|c|h|json|ini)$/i.test(path)
const caseDocument = (path: string) => /\.(md|txt|json)$/i.test(path) && /enclosure|housing|mechanical|case/i.test(path)

export function CodeView({ project }: { project: string }) {
  return <Panel title="Project source files"><FileViewer projectId={project} filter={code} /></Panel>
}

export function CaseView({ project, artifacts }: { project: string; artifacts: Artifact[] }) {
  const calculation = artifacts.find((a): a is Artifact & { type: 'MechanicalCalculation'; content: Calculation } => a.type === 'MechanicalCalculation')
  return <div className="space-y-4">
    <EnclosureWorkspace project={project} />
    <Panel title="Enclosure and mechanical files">
      <p className="mb-3 text-dim">Shows matching text documentation. Physical fit remains unverified.</p>
      <FileViewer projectId={project} filter={caseDocument} />
    </Panel>
    {calculation && <Panel title="Mechanical calculations"><CalculationView c={calculation.content} /><Source a={calculation} /></Panel>}
  </div>
}

export function ChatView({ project }: { project: string }) {
  return <Panel title="Project conversation"><p className="mb-3 text-dim">Open the engineering assistant with this project selected.</p>
    <a className="btn-main" href={`#/assistant/${encodeURIComponent(project)}`}>Open project chat</a>
  </Panel>
}
