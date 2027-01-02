import { useState, type FormEvent } from 'react'
import { call, TOKEN, useLoad } from '../../api'
import { Empty, Field, Loading, Panel, Problem, useAction } from '../../ui'

type Mount = { x: number; y: number }
type Spec = { board_thickness: number; component_height: number; standoff_height: number; side_clearance: number
  top_clearance: number; wall: number; floor: number; mounts: Mount[]; post_diameter?: number; bore_diameter?: number }
type Plan = { board_id: string; project_id: string | null; board_status: string; inputs: Spec; source: string
  dimensions_mm: { board_width: number; board_height: number; outer_width: number; outer_height: number; outer_depth: number; board_offset: number }
  limitations: string[] }
type BoardLine = { id: string; project: string; status: string }

const fields: [keyof Omit<Spec, 'mounts'>, string][] = [
  ['board_thickness', 'Board thickness'], ['component_height', 'Height above board'],
  ['standoff_height', 'Standoff height'], ['side_clearance', 'Side clearance'],
  ['top_clearance', 'Top clearance'], ['wall', 'Wall thickness'], ['floor', 'Floor thickness'],
]

function TrayPreview({ plan }: { plan: Plan }) {
  const d = plan.dimensions_mm, s = plan.inputs, o = d.board_offset
  const project = ([x, y, z]: number[]) => [x - y, (x + y) / 2 - z]
  const polygon = (points: number[][]) => points.map((p) => project(p).join(',')).join(' ')
  const w = d.outer_width, h = d.outer_height, z = d.outer_depth, t = s.wall, f = s.floor
  const bounds = [project([0, h, z]), project([w, 0, z]), project([0, 0, z]), project([w, h, 0])]
  const xs = bounds.map((p) => p[0]), ys = bounds.map((p) => p[1])
  const view = [Math.min(...xs) - 5, Math.min(...ys) - 5, Math.max(...xs) - Math.min(...xs) + 10, Math.max(...ys) - Math.min(...ys) + 10]
  return <div className="grid gap-3 lg:grid-cols-2">
    <figure><svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Tray plan and board mounting coordinates" className="w-full rounded border border-line bg-ink">
      <rect x={0} y={0} width={w} height={h} className="fill-panel stroke-dim" strokeWidth={0.5} />
      <rect x={t} y={t} width={w - 2 * t} height={h - 2 * t} className="fill-ink stroke-line" strokeWidth={0.5} />
      <rect x={o} y={o} width={d.board_width} height={d.board_height} className="fill-accent/10 stroke-accent" strokeWidth={0.7} strokeDasharray="2 1" />
      {s.mounts.map((m, i) => <g key={i}><circle cx={o + m.x} cy={o + m.y} r={(s.post_diameter ?? 0) / 2} className="fill-panel stroke-accent" strokeWidth={0.5} />
        <circle cx={o + m.x} cy={o + m.y} r={(s.bore_diameter ?? 0) / 2} className="fill-ink stroke-dim" strokeWidth={0.4} /></g>)}
    </svg><figcaption className="text-xs text-dim">Plan view. Dashed outline is the board.</figcaption></figure>
    <figure><svg viewBox={view.join(' ')} role="img" aria-label="Isometric projection of the open tray" className="w-full rounded border border-line bg-ink">
      <polygon points={polygon([[0, 0, f], [w, 0, f], [w, h, f], [0, h, f]])} className="fill-panel stroke-dim" strokeWidth={0.6} />
      <polygon points={polygon([[0, 0, f], [w, 0, f], [w, 0, z], [0, 0, z]])} className="fill-raised stroke-dim" strokeWidth={0.6} />
      <polygon points={polygon([[0, 0, f], [0, h, f], [0, h, z], [0, 0, z]])} className="fill-raised stroke-dim" strokeWidth={0.6} />
      {s.mounts.map((m, i) => { const [x, y] = project([o + m.x, o + d.board_height - m.y, f + s.standoff_height])
        return <g key={i}><ellipse cx={x} cy={y} rx={(s.post_diameter ?? 0) / Math.sqrt(2)} ry={(s.post_diameter ?? 0) / (2 * Math.sqrt(2))} className="fill-accent/40 stroke-accent" strokeWidth={0.6} />
          <ellipse cx={x} cy={y} rx={(s.bore_diameter ?? 0) / Math.sqrt(2)} ry={(s.bore_diameter ?? 0) / (2 * Math.sqrt(2))} className="fill-ink stroke-accent" strokeWidth={0.4} /></g> })}
      <polygon points={polygon([[0, h, 0], [w, h, 0], [w, h, z], [0, h, z]])} className="fill-panel/75 stroke-dim" strokeWidth={0.6} />
      <polygon points={polygon([[w, 0, 0], [w, h, 0], [w, h, z], [w, 0, z]])} className="fill-raised/75 stroke-dim" strokeWidth={0.6} />
    </svg><figcaption className="text-xs text-dim">Isometric tray outline. Board and components omitted.</figcaption></figure>
  </div>
}

export function EnclosureHandoff({ boardId }: { boardId: string }) {
  const [plan, setPlan] = useState<Plan>(), [spec, setSpec] = useState<Spec>()
  const action = useAction()
  const path = `/electronics/boards/${encodeURIComponent(boardId)}/enclosure`
  const prepare = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    void action.run(async () => {
      const mounts = String(data.get('mounts') ?? '').trim().split(/\r?\n/).filter(Boolean).map((line) => {
        const pair = line.split(',').map((v) => v.trim())
        if (pair.length !== 2 || pair.some((v) => !v || !Number.isFinite(Number(v)))) throw new Error('Enter each mount as x,y in millimetres.')
        return { x: Number(pair[0]), y: Number(pair[1]) }
      })
      if (!mounts.length && (data.get('post_diameter') || data.get('bore_diameter'))) throw new Error('Enter mount coordinates or clear the diameters.')
      const next = { ...Object.fromEntries(fields.map(([k]) => [k, Number(data.get(k))])), mounts,
        ...(mounts.length ? { post_diameter: Number(data.get('post_diameter')), bore_diameter: Number(data.get('bore_diameter')) } : {}) } as Spec
      const result = await call<Plan>(path, 'POST', next)
      setSpec(next); setPlan(result)
    })
  }
  const download = () => action.run(async () => {
    const r = await fetch(`/api${path}/pack`, { method: 'POST', headers: {
      'Content-Type': 'application/json', Authorization: `Bearer ${localStorage.getItem(TOKEN) ?? ''}`,
    }, body: JSON.stringify(spec) })
    if (!r.ok) throw new Error((await r.json().catch(() => undefined))?.detail ?? 'Could not prepare the handoff.')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(await r.blob()); a.download = 'enclosure-handoff.zip'; a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
  })
  return <Panel title="Enclosure handoff" action={<span className="text-xs text-dim">Dimension-driven preview · mm</span>}>
    <p className="mb-3 max-w-prose text-sm text-dim">Enter dimensions in millimetres. Board outline comes from the saved PCB. Use measured or documented values for the remaining fields.</p>
    <form onSubmit={prepare} onChange={() => { setPlan(undefined); setSpec(undefined) }} className="space-y-3">
      <fieldset disabled={action.busy} className="grid gap-3 sm:grid-cols-2">
        {fields.map(([key, label]) => <Field key={key} label={label}><input name={key} type="number" step="any" min={key === 'component_height' ? 0 : 0.01} required /></Field>)}
        <Field label="Mount coordinates" hint="Optional. One x,y pair per line, from the board’s top-left corner."><textarea name="mounts" rows={3} placeholder="x,y" /></Field>
        <div className="space-y-2">
          <Field label="Post diameter"><input name="post_diameter" type="number" step="any" min="0.01" /></Field>
          <Field label="Bore diameter"><input name="bore_diameter" type="number" step="any" min="0.01" /></Field>
        </div>
      </fieldset>
      <button className="btn-main" disabled={action.busy}>Preview enclosure</button>
    </form>
    <Problem>{action.error}</Problem>
    {plan && spec && <div className="mt-4 space-y-3 border-t border-line pt-4">
      <p className="font-mono text-sm">Outer tray {plan.dimensions_mm.outer_width.toFixed(2)} × {plan.dimensions_mm.outer_height.toFixed(2)} × {plan.dimensions_mm.outer_depth.toFixed(2)} mm. <span className="font-sans text-dim">PCB status {plan.board_status}.</span></p>
      <TrayPreview plan={plan} />
      <ul className="list-disc pl-5 text-warn">{plan.limitations.map((x) => <li key={x}>{x}</li>)}</ul>
      <details><summary>OpenSCAD source</summary><pre className="code max-h-64">{plan.source}</pre></details>
      <button type="button" className="btn" disabled={action.busy} onClick={download}>Download handoff ZIP</button>
    </div>}
  </Panel>
}

export function EnclosureWorkspace({ project }: { project: string }) {
  const boards = useLoad<BoardLine[]>(`/electronics/boards?project_id=${encodeURIComponent(project)}`)
  const [chosen, choose] = useState('')
  const id = chosen || boards.data?.[0]?.id
  return <div className="space-y-3">
    <Problem retry={boards.reload}>{boards.error}</Problem>
    {!boards.data ? !boards.error && <Loading what="Loading project boards" /> : !boards.data.length
      ? <Empty>Make and save a PCB in the PCB view before preparing an enclosure.</Empty> : <>
        <Field label="Source PCB"><select value={id} onChange={(e) => choose(e.target.value)}>
          {boards.data.map((b) => <option key={b.id} value={b.id}>{b.project} · {b.id.slice(0, 8)} · {b.status}</option>)}
        </select></Field>
        {id && <EnclosureHandoff key={id} boardId={id} />}
      </>}
  </div>
}
