import { useEffect, useState } from 'react'
import { call, TOKEN, useLoad } from '../../api'
import { Badge, Empty, Field, List, Loading, Panel, Problem, useAction, useNotify, when, type Tone } from '../../ui'
import { useWork } from '../../work'
import { FoldedList, Table } from '../Table'
import { EnclosureHandoff } from './Enclosure'

type Status = 'rule_checked' | 'has_errors' | 'not_routed'
type Finding = { severity: string; type: string; text: string; where: string[] }
type BoardLine = { id: string; project_id: string | null; project: string; circuit_version: number | null; approved: boolean; created_at: string; status: Status; routed: number; nets: number; version: string; errors: number }
type Made = Omit<BoardLine, 'errors'> & {
  seconds: number; not_covered: string[]; files: { name: string; bytes: number; sha256: string }[]
  drc: { errors: Finding[]; warnings: Finding[]; unconnected: number }
  board: { name: string; width_mm: number; height_mm: number; notes: string[]; nets: { name: string; width_mm: number; why: string; thin?: string[]; joins: string[]; routed: boolean }[] }
}

const STATUS: Record<Status, [string, Tone]> = { rule_checked: ['Passed KiCad’s rule check', 'accent'], has_errors: ['Has errors', 'bad'], not_routed: ['Not all nets are routed', 'warn'] }
const State = ({ status }: { status: Status }) => <Badge tone={STATUS[status]?.[1] ?? 'dim'} open={status !== 'rule_checked'}><span className="whitespace-normal">{STATUS[status]?.[0] ?? status}</span></Badge>
const FILES: Record<string, string> = {
  'board.kicad_pcb': 'The board, to open in KiCad', 'board.kicad_pro': 'Its limits for KiCad. Keep it next to the board', 'drc.json': 'KiCad’s rule check report', 'preview.png': 'The picture', 'gerbers.zip': 'Gerber and drill files', 'positions.csv': 'Where each part sits', 'layers.pdf': 'Drawing of each layer', 'bom.csv': 'List of parts',
  'circuit.kicad_sch': 'The schematic, to open in KiCad', 'schematic.pdf': 'The schematic, to read or print',
}
const size = (bytes: number) => (bytes < 1000 ? `${bytes} B` : `${Math.round(bytes / 1000)} kB`)

/** A file behind the token. A plain link could not send it. */
async function blob(path: string): Promise<Blob> {
  const r = await fetch(`/api${path}`, { headers: { Authorization: `Bearer ${localStorage.getItem(TOKEN) ?? ''}` } })
  if (!r.ok) throw new Error((await r.json().catch(() => undefined))?.detail ?? `Dagsmith answered with error ${r.status}`)
  return r.blob()
}

function Picture({ made }: { made: Made }) {
  const has = made.files.some((f) => f.name === 'preview.png')
  const [url, setUrl] = useState<string>(), [error, setError] = useState<string>()
  useEffect(() => {
    if (!has) return
    let gone = false, mine: string | undefined
    blob(`/electronics/boards/${made.id}/preview`).then((b) => { if (!gone) setUrl(mine = URL.createObjectURL(b)) }, (e: Error) => { if (!gone) setError(e.message) })
    return () => { gone = true; if (mine) URL.revokeObjectURL(mine) }
  }, [made.id, has])
  if (!has) return <p className="text-dim">There is no picture of this board.</p>
  if (error) return <Problem>{`The picture did not load: ${error}`}</Problem>
  return url ? <figure><img src={url} alt={`${made.board.name} from above, drawn by KiCad`} className="w-full rounded-md border border-line" /><figcaption className="mt-1 text-xs text-dim">Drawn by KiCad. It is not a photo.</figcaption></figure> : <Loading what="Loading the picture" lines={5} />
}

function Files({ made }: { made: Made }) {
  const { busy, error, run } = useAction()
  const save = (name: string) => run(async () => {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(await blob(`/electronics/boards/${made.id}/files/${encodeURIComponent(name)}`))
    a.download = name
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
  })
  return (
    <div className="space-y-2">
      {made.status !== 'rule_checked' && <p className="text-warn">There are no files for a factory, because this board did not pass the check.</p>}
      <ul className="divide-y divide-line">{made.files.map((f) => (
        <li key={f.name} className="flex flex-wrap items-center justify-between gap-2 py-2"><span className="min-w-0 break-words">{FILES[f.name] ?? f.name} <span className="text-dim">({f.name}, {size(f.bytes)})</span></span>
          <button type="button" className="btn" disabled={busy} aria-label={`Download ${f.name}`} onClick={() => save(f.name)}>Download</button></li>
      ))}</ul>
      <Problem>{error}</Problem>
    </div>
  )
}

const finding = (v: Finding) => <>{v.text}{v.where.length > 0 && <span className="text-dim">: {v.where.join(', ')}</span>}</>

function One({ id }: { id: string }) {
  const { data: made, error, reload } = useLoad<Made>(`/electronics/boards/${encodeURIComponent(id)}`)
  if (!made) return error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Loading the board" lines={6} />
  const { drc, board } = made
  return (
    <Panel title={`${made.project}, ${when(made.created_at)}`} action={<State status={made.status} />}>
      <div className="space-y-4">
        <p className="rounded-md border border-warn/50 bg-warn/10 px-3 py-2 font-medium text-warn">Not for ordering before a person checked it.</p>
        {!made.approved && <p className="text-warn">{made.circuit_version === null ? 'This is Dagsmith’s own reference design. Nobody has approved its circuit.' : `The circuit behind this board (version ${made.circuit_version}) was not approved when the board was made.`}</p>}
        <p>{board.width_mm} x {board.height_mm} mm. {made.routed} of {made.nets} nets are routed. {drc.errors.length} errors, {drc.warnings.length} warnings and {drc.unconnected} open connections in the check by {made.version}.</p>
        <div className="grid min-w-0 items-start gap-4 xl:grid-cols-2">
          <Picture made={made} />
          <div><h3 className="font-semibold">Files</h3><Files made={made} /></div>
        </div>
        <List title="Errors" tone="text-bad" items={drc.errors.map(finding)} />
        <FoldedList title="Warnings" items={drc.warnings.map(finding)} />
        <Table caption="Nets" head={['Net', 'Track', 'Why this width', 'Joins', 'Routed']} rows={board.nets.map((n) => [n.name, <span className="whitespace-nowrap">{n.width_mm} mm</span>, <>{n.why}{!!n.thin?.length && <span className="block text-dim">Thin track, little current: {n.thin.join(', ')}</span>}</>, n.joins.join(', '), n.routed ? 'Yes' : <span className="text-warn">No</span>])} />
        <List title="Check these before you buy anything" tone="text-warn" items={board.notes} />
        <List title="Not covered" tone="text-warn" items={made.not_covered} />
        <details><summary>Prepare enclosure handoff</summary><div className="mt-3"><EnclosureHandoff boardId={made.id} /></div></details>
      </div>
    </Panel>
  )
}

/** A circuit board for the newest circuit of a project, with KiCad's own check. */
export function Board({ projectId }: { projectId?: string }) {
  const { projects } = useWork()
  const list = useLoad<BoardLine[]>('/electronics/boards')
  const [chosen, choose] = useState<string>()
  const boards = list.data?.filter((b) => !projectId || b.project_id === projectId)
  const { busy, error, submit } = useAction(), say = useNotify()
  const make = submit(async (f) => {
    const made = await call<Made>(`/electronics/boards/${encodeURIComponent(f.project)}`, 'POST')
    choose(made.id)
    say(`${made.project}: the board is made. ${STATUS[made.status][0]}`, STATUS[made.status][1])
    await list.reload()
  })
  const shown = chosen ?? boards?.[0]?.id
  return (
    <div className="space-y-5">
      <Panel title="Make a board" action={<span className="text-xs text-dim">Generated output · KiCad rule check</span>}>
        <p className="mb-3 max-w-prose text-sm text-dim">Dagsmith places and routes the newest circuit of a project, or one of its own designs. KiCad checks the result. This takes one to two minutes.</p>
        <form onSubmit={make} className="flex flex-wrap items-end gap-3">
          <Field label="Circuit"><select name="project">{projectId
            ? <option value={projectId}>{projects?.find((p) => p.id === projectId)?.name ?? projectId}</option>
            : <>{projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}<option value="power-supply">Programmable power supply (reference)</option><option value="microfactory">Microfactory (reference)</option></>}</select></Field>
          <button className="btn-main" disabled={busy || !projects}>{busy ? 'Making the board…' : 'Make the board'}</button>
        </form>
        <div className="mt-3 empty:hidden"><Problem>{error}</Problem></div>
      </Panel>
      {busy && <Loading what="Making the board" />}
      <Problem retry={list.reload}>{list.error}</Problem>
      {shown && <One key={shown} id={shown} />}
      {boards && (!boards.length ? <Empty>No board is made yet.</Empty> : (
        <Panel title={projectId ? 'Project boards' : 'All boards'} action={<span className="text-xs text-dim">{boards.length} generated</span>}><Table caption="" head={['Made', 'Project', 'State', 'Nets routed', 'Circuit']} rows={boards.map((b) => [
          <button type="button" className="link text-left" aria-current={b.id === shown || undefined} onClick={() => choose(b.id)}>{when(b.created_at)}</button>, b.project, <State status={b.status} />, `${b.routed} of ${b.nets}`, `${b.circuit_version === null ? 'Reference design' : `Version ${b.circuit_version}`}${b.approved ? '' : ', not approved'}`])} /></Panel>
      ))}
    </div>
  )
}
