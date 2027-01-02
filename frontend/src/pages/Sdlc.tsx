import { useState } from 'react'
import { call, downloadFile, useLoad, type Project } from '../api'
import { Badge, Empty, Field, Loading, Panel, Problem, Tabs, useAction, when, words, type Tone } from '../ui'
import { CodeChanges, Releases, TestRuns } from './Repositories'

export type StageGate = {
  id: string; gate_code: string; outcome: string; criteria: { code: string; met: boolean; blocking: boolean; detail: string }[]
  inputs: Record<string, unknown>; evaluator_version: string; reason: string; created_by: string; created_at: string
}
export type StageVisit = {
  id: string; project_id: string; stage_code: string; name: string; workstream: string; visit_no: number
  status: string; entered_at: string | null; exited_at: string | null; entered_via_transition_id: string | null
  latest_gate: StageGate | null; gate_stale: boolean
  gate_support?: 'gate_supported' | 'record_only'
  evidence: string // digest of what the gate rests on. An approval sends back the one that was on the screen
}
export type Criterion = {
  id: string; requirement_version_id: string; requirement_version: number; text: string; verification_method: string
  status: string; created_by: string; created_at: string
}
export type RequirementVersion = {
  id: string; version: number; title: string; description: string; kind: string; priority: string
  verification_method: string; source: string; status: string; created_by: string; created_at: string
  acceptance_criteria: Criterion[]
}
export type Requirement = RequirementVersion & {
  project_id: string; key: string; current_version: number; created_at: string; updated_at: string; versions: RequirementVersion[]
}
export type ProductBrief = {
  id: string; project_id: string; version: number; problem: string; target_users: string; outcomes: string[]
  scope: string; non_goals: string; assumptions: string[]; open_questions: string[]; success_measures: string[]
  status: string; created_by: string; created_at: string
}
export type StoryVersion = {
  id: string; version: number; title: string; persona: string; action: string; benefit: string; priority: string
  status: string; created_by: string; created_at: string
}
export type Story = {
  id: string; project_id: string; key: string; current_version: number; status: string; created_at: string
  updated_at: string; title: string; persona: string; action: string; benefit: string; priority: string
  versions: StoryVersion[]
}
export type Risk = {
  id: string; project_id: string; key: string; title: string; description: string; likelihood: string
  impact: string; mitigation: string; owner_role: string; status: string; reason: string; created_at: string; updated_at: string
}
export type Adr = {
  id: string; project_id: string; key: string; version: number; title: string; context: string; decision: string
  consequences: string; status: string; decided_by: string | null; decided_at: string | null; created_by: string
  created_at: string
}
export type Milestone = {
  id: string; project_id: string; stage_code: string | null; name: string; description: string; status: string
  created_at: string; updated_at: string
}
export type SdlcOverview = {
  lifecycle_type: string; project_type: string | null; stages: StageVisit[]; requirements: Requirement[]
  brief: ProductBrief | null; summary: Record<string, number>; open_gaps: string[]
}

export const STAGES = [
  ['INCEPTION', 'Inception and requirements'], ['PLANNING', 'Planning and architecture'], ['DEVELOPMENT', 'Development'],
  ['QA', 'Quality assurance and testing'], ['BUILD_RELEASE', 'Build and release'], ['CICD', 'CI/CD integration'],
  ['DEPLOYMENT', 'Deployment'], ['OPERATIONS', 'Operations and monitoring'], ['MAINTENANCE', 'Maintenance'],
  ['FEEDBACK', 'Feedback and iteration'],
] as const

const stageName = (code: string | null) => (code ? STAGES.find(([c]) => c === code)?.[1] ?? code : 'Any stage')
const isOpen = (status: string) => status === 'active' || status === 'gate_pending' || status === 'blocked'
const tone = (status: string): Tone => {
  if (['passed', 'approved', 'accepted', 'done', 'satisfied'].includes(status)) return 'good'
  if (['failed', 'rejected', 'returned', 'blocked'].includes(status)) return 'bad'
  if (['gate_pending', 'pending', 'proposed', 'open', 'planned', 'active'].includes(status)) return status === 'active' ? 'accent' : 'warn'
  return 'dim'
}
const lineList = (value: string) => value.split('\n').map((x) => x.trim()).filter(Boolean)

type StagePolicy = { stage: string; support: string; entry: string; records: string[]; validation: string; approval: string; exit: string }
type LifecyclePlan = { workstreams: Record<string, StagePolicy[]>; proposed: { stage: string; current_stage: string | null }[]; note: string }
type StageHistory = { gates: StageGate[]; transitions: { id: string; kind: string; reason: string; created_by: string; created_at: string; from_visit_id: string | null; to_visit_id: string | null }[] }

function LifecyclePlanDetails({ projectId }: { projectId: string }) {
  const { data, error, reload } = useLoad<LifecyclePlan>(`/projects/${projectId}/sdlc/plan`)
  if (error) return <Problem retry={reload}>{error}</Problem>
  if (!data) return <Loading what="Loading lifecycle plan" />
  return <div className="space-y-4">
    {Object.entries(data.workstreams).map(([stream, stages]) => <div key={stream} className="space-y-2">
      <h3 className="font-medium">{words(stream)} workstream</h3>
      {stages.map((s) => <details key={s.stage} className="rounded border border-line p-3 text-sm">
        <summary className="cursor-pointer">{s.stage} · {s.support === 'gate_supported' ? 'Gate supported' : 'Record only'}</summary>
        <dl className="mt-2 space-y-1 text-dim">{[['Entry', s.entry], ['Required records', s.records.join(', ') || 'Not defined'],
          ['Validation', s.validation], ['Approval', s.approval], ['Exit', s.exit]].map(([label, value]) => <div key={label}><dt className="inline font-medium">{label} </dt><dd className="inline">{value}</dd></div>)}</dl>
      </details>)}
    </div>)}
    <div><h3 className="font-medium">Proposed expansion</h3><p className="text-sm text-dim">{data.note}</p>
      <ul className="mt-2 grid gap-1 text-sm sm:grid-cols-2">{data.proposed.map((s) => <li key={s.stage}>{s.stage} · {s.current_stage ? `Related to ${s.current_stage}` : 'Planned'}</li>)}</ul>
    </div>
  </div>
}

function HistoryDetails({ visitId }: { visitId: string }) {
  const { data, error, reload } = useLoad<StageHistory>(`/stage-visits/${visitId}/history`)
  if (error) return <Problem retry={reload}>{error}</Problem>
  if (!data) return <Loading what="Loading stage history" />
  return <div className="mt-2 space-y-2 text-sm">
    {!data.gates.length && !data.transitions.length && <p className="text-dim">No gate evaluations or transitions recorded.</p>}
    {data.gates.map((g) => <details key={g.id} className="rounded border border-line p-2">
      <summary className="cursor-pointer">{g.gate_code} · {words(g.outcome)} · {g.created_by} · {when(g.created_at)}</summary>
      {g.reason && <p>{g.reason}</p>}
      <ul className="mt-1 list-disc pl-4">{g.criteria.map((c) => <li key={c.code}>{c.met ? 'Met' : 'Not met'} · {c.detail}</li>)}</ul>
      <p className="text-xs text-dim">Evaluator {g.evaluator_version}</p>
    </details>)}
    {data.transitions.map((t) => <p key={t.id}>{words(t.kind)} · {t.created_by} · {when(t.created_at)} · {t.reason}</p>)}
  </div>
}

function Metrics({ summary }: { summary: Record<string, number> }) {
  const rows: [string, number, string][] = [
    ['Stages passed', summary.stages_passed ?? 0, `of ${summary.stages_total ?? 0}`],
    ['Requirements approved', summary.requirements_approved ?? 0, `of ${summary.requirements_total ?? 0}`],
    ['Must-haves without criteria', summary.must_without_criteria ?? 0, 'need acceptance criteria'],
    ['Verified requirements', summary.verified_requirements ?? 0, 'by a linked test'],
    ['Stale gates', summary.stale_gates ?? 0, 'need re-evaluation'],
  ]
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
      {rows.map(([label, value, hint]) => (
        <div key={label} className="panel !p-4">
          <p className="text-xs text-dim">{label}</p>
          <p className="mt-1 text-2xl font-semibold">{value}</p>
          <p className="text-xs text-dim">{hint}</p>
        </div>
      ))}
    </div>
  )
}

function GateDetails({ visit }: { visit: StageVisit }) {
  const gate = visit.latest_gate
  if (!gate) return null
  return (
    <div className="mt-2 rounded border border-line/70 bg-raised/40 p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={tone(gate.outcome)}>{words(gate.outcome)}</Badge>
        <span className="text-dim">{gate.gate_code}</span>
        {visit.gate_stale && <Badge tone="warn" open>Stale: records changed since this gate</Badge>}
      </div>
      {gate.reason && <p className="mt-1 break-words text-dim">{gate.reason}</p>}
      {gate.criteria.length > 0 && (
        <ul className="mt-2 space-y-1">
          {gate.criteria.map((c) => (
            <li key={c.code} className="flex flex-wrap items-baseline gap-2">
              <Badge tone={c.met ? 'good' : 'bad'}>{c.met ? 'Met' : 'Not met'}</Badge>
              <span className="break-words">{c.detail}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-2 text-xs text-dim">Checked by {gate.created_by}, {when(gate.created_at)}. Evaluator {gate.evaluator_version}.</p>
    </div>
  )
}

function StageRow({ visit, all, changed }: { visit: StageVisit; all: StageVisit[]; changed: () => Promise<void> }) {
  const action = useAction()
  const [historyOpen, setHistoryOpen] = useState(false)
  const [qa, setQa] = useState(false)
  const [approve, setApprove] = useState(false)
  const [reason, setReason] = useState('')
  const [back, setBack] = useState('')
  const sameStream = all.filter((v) => v.workstream === visit.workstream)
  const busyStream = sameStream.some((v) => isOpen(v.status))
  const canStart = visit.status === 'planned' && visit.stage_code === STAGES[0][0]
  const newest = !sameStream.some((v) => v.stage_code === visit.stage_code && v.visit_no > visit.visit_no)
  const mine = STAGES.map(([c]) => c).filter((c) => sameStream.some((v) => v.stage_code === c)) // a shared workstream has only some stages
  const next = mine[mine.findIndex((c) => c === visit.stage_code) + 1]
  const earlier = mine.slice(0, mine.findIndex((c) => c === visit.stage_code))

  const post = (path: string, body?: unknown) => action.run(async () => {
    await call(path, 'POST', body)
    await changed()
  })
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium">{visit.name} <span className="font-mono text-xs text-dim">{visit.stage_code}</span></p>
          <p className="text-xs text-dim">Workstream: {words(visit.workstream)}. Visit {visit.visit_no}.{visit.entered_at ? ` Entered ${when(visit.entered_at)}.` : ''}</p>
          {visit.gate_support === 'record_only' && <p className="text-xs text-warn">Record only · Gate evaluator unavailable</p>}
        </div>
        <Badge tone={tone(visit.status)} open={isOpen(visit.status) || visit.status === 'planned'}>{words(visit.status)}</Badge>
      </div>
      <GateDetails visit={visit} />
      {visit.status !== 'planned' && <div className="mt-2">
        <button type="button" className="btn-quiet" aria-expanded={historyOpen} onClick={() => setHistoryOpen(!historyOpen)}>Gate and transition history</button>
        {historyOpen && <HistoryDetails visitId={visit.id} />}
      </div>}
      {canStart && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <button type="button" className="btn" disabled={action.busy} onClick={() => post(`/stage-visits/${visit.id}/start`)}>Start stage</button>
          <span className="text-xs text-dim">The next stage opens when this one has passed.</span>
        </div>
      )}
      {isOpen(visit.status) && visit.gate_support === 'record_only' && <p className="mt-2 text-sm text-dim">This stage cannot pass until a gate evaluator is implemented.</p>}
      {isOpen(visit.status) && visit.gate_support !== 'record_only' && (
        <form className="mt-3 space-y-2 rounded border border-line/70 p-3" onSubmit={(e) => {
          e.preventDefault()
          void post(`/stage-visits/${visit.id}/evaluate-gate`, { approve, qa_reviewed: qa, reason, evidence: visit.evidence })
        }}>
          <p className="text-sm font-medium">Evaluate gate</p>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={qa} onChange={(e) => setQa(e.target.checked)} />QA review confirmed by me</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={approve} onChange={(e) => setApprove(e.target.checked)} />I approve this baseline or gate</label>
          <Field label="Reason or note"><input value={reason} maxLength={8000} onChange={(e) => setReason(e.target.value)} placeholder="Why the gate should pass or wait" /></Field>
          <button type="submit" className="btn-main" disabled={action.busy}>Evaluate gate</button>
          <p className="text-xs text-dim">The server checks stored records. A gate passes only when its criteria are met and both boxes are checked.</p>
        </form>
      )}
      {isOpen(visit.status) && earlier.length > 0 && (
        <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={(e) => {
          e.preventDefault()
          if (back) void post(`/stage-visits/${visit.id}/transition`, { kind: 'return', target_stage: back, reason: 'Returned by user' })
        }}>
          <Field label="Return to an earlier stage">
            <select value={back} onChange={(e) => setBack(e.target.value)}><option value="">Choose a stage</option>{earlier.map((c) => <option key={c} value={c}>{stageName(c)}</option>)}</select>
          </Field>
          <button type="submit" className="btn" disabled={action.busy || !back}>Return</button>
        </form>
      )}
      {visit.status === 'passed' && newest && !busyStream && (
        <div className="mt-3 flex flex-wrap gap-2">
          {next && !visit.gate_stale && (
            <button type="button" className="btn" disabled={action.busy} onClick={() => post(`/stage-visits/${visit.id}/transition`, { kind: 'forward', target_stage: next, reason: 'Gate passed; moving forward' })}>
              Move forward to {stageName(next)}
            </button>
          )}
          <button type="button" className="btn" disabled={action.busy} onClick={() => post(`/stage-visits/${visit.id}/transition`, { kind: 'reopen', target_stage: visit.stage_code, reason: 'Reopened by user' })}>
            {visit.gate_stale ? 'Reopen and check again' : 'Reopen stage'}
          </button>
        </div>
      )}
      <Problem>{action.error}</Problem>
    </li>
  )
}

function LifecycleTab({ project }: { project: Project }) {
  const { data, error, reload } = useLoad<SdlcOverview>(`/projects/${project.id}/sdlc`)
  const exportAction = useAction()
  const [planOpen, setPlanOpen] = useState(false)
  if (!data && !error) return <Loading what="Loading the software lifecycle" />
  return (
    <div className="space-y-5">
      <Problem retry={reload}>{error}</Problem>
      {data && (
        <>
          <Metrics summary={data.summary} />
          <Panel title="Lifecycle plan">
            <button type="button" className="btn" aria-expanded={planOpen} onClick={() => setPlanOpen(!planOpen)}>{planOpen ? 'Close plan' : 'Inspect gates and proposed stages'}</button>
            {planOpen && <div className="mt-3"><LifecyclePlanDetails projectId={project.id} /></div>}
          </Panel>
          <Panel title="Software handoff">
            <p className="mb-3 text-sm text-dim">Download the recorded requirements, decisions, proposals, test runs and releases as Markdown. Exporting does not run tests or check release files.</p>
            <button type="button" className="btn" disabled={exportAction.busy} onClick={() => void exportAction.run(() => downloadFile(`/projects/${project.id}/sdlc/handoff`, 'software-handoff.md'))}>Download handoff</button>
            <Problem>{exportAction.error}</Problem>
          </Panel>
          <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
            <Panel title="Stages">
              {data.stages.length === 0 ? <Empty>No software lifecycle stages exist for this project.</Empty> : (
                <ol className="divide-y divide-line">
                  {data.stages.map((v) => <StageRow key={v.id} visit={v} all={data.stages} changed={reload} />)}
                </ol>
              )}
            </Panel>
            <div className="space-y-5">
              <Panel title="Open gaps">
                {data.open_gaps.length === 0 ? <p className="text-good">No open inception gaps are recorded.</p> : (
                  <ul className="list-disc space-y-1 pl-5 text-sm marker:text-dim">{data.open_gaps.map((g) => <li key={g} className="break-words">{g}</li>)}</ul>
                )}
              </Panel>
              <Panel title="Lifecycle rules">
                <ul className="list-disc space-y-1 pl-5 text-sm text-dim marker:text-dim">
                  <li>Requirements, decisions and QA items stay proposed until a human approves them.</li>
                  <li>Editing a requirement creates a new version and marks an earlier baseline gate stale.</li>
                  <li>Gates use stored records only. Passing one stage does not pass later stages.</li>
                  <li>Deployment and production actions stay outside this view and need their own approval.</li>
                </ul>
              </Panel>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

function BriefForm({ project, reload }: { project: Project; reload: () => Promise<void> }) {
  const action = useAction()
  const submit = action.submit(async (f) => {
    const outcomes = lineList(f.outcomes), measures = lineList(f.success_measures)
    if (!outcomes.length || !measures.length) throw new Error('Outcomes and success measures need at least one line each.')
    await call(`/projects/${project.id}/product-briefs`, 'POST', {
      problem: f.problem, target_users: f.target_users, outcomes, scope: f.scope, non_goals: f.non_goals,
      assumptions: lineList(f.assumptions), open_questions: lineList(f.open_questions), success_measures: measures,
    })
    await reload()
  })
  return (
    <form onSubmit={submit} className="space-y-3">
      <Field label="Problem statement"><textarea name="problem" rows={2} required maxLength={8000} /></Field>
      <Field label="Target users"><textarea name="target_users" rows={2} maxLength={8000} /></Field>
      <div className="grid gap-3 md:grid-cols-2">
        <Field label="Outcomes" hint="One per line"><textarea name="outcomes" rows={3} required maxLength={8000} /></Field>
        <Field label="Success measures" hint="One per line"><textarea name="success_measures" rows={3} required maxLength={8000} /></Field>
      </div>
      <Field label="Scope"><textarea name="scope" rows={2} required maxLength={8000} /></Field>
      <Field label="Non-goals"><textarea name="non_goals" rows={2} required maxLength={8000} /></Field>
      <div className="grid gap-3 md:grid-cols-2">
        <Field label="Assumptions" hint="One per line"><textarea name="assumptions" rows={2} maxLength={8000} /></Field>
        <Field label="Open questions" hint="One per line"><textarea name="open_questions" rows={2} maxLength={8000} /></Field>
      </div>
      <Problem>{action.error}</Problem>
      <button className="btn-main" disabled={action.busy}>{action.busy ? 'Saving…' : 'Save product brief'}</button>
    </form>
  )
}

function RequirementsPanel({ project }: { project: Project }) {
  const briefs = useLoad<ProductBrief[]>(`/projects/${project.id}/product-briefs`)
  const reqs = useLoad<Requirement[]>(`/projects/${project.id}/requirements?include_history=true`)
  const add = useAction()
  const latest = briefs.data?.[0]
  const create = add.submit(async (f) => {
    await call(`/projects/${project.id}/requirements`, 'POST', {
      title: f.title, description: f.description, kind: f.kind, priority: f.priority,
      verification_method: f.verification_method, source: f.source,
    })
    await reqs.reload()
  })
  return (
    <div className="space-y-5">
      <Panel title={latest ? `Product brief version ${latest.version}` : 'Product brief'}>
        <Problem retry={briefs.reload}>{briefs.error}</Problem>
        {!briefs.data && !briefs.error && <Loading what="Loading the product brief" />}
        {latest && (
          <div className="mb-4 space-y-2 rounded border border-line/70 p-3 text-sm">
            <Badge tone={tone(latest.status)} open={latest.status === 'proposed'}>{words(latest.status)}</Badge>
            <p><span className="text-dim">Problem:</span> {latest.problem}</p>
            <p><span className="text-dim">Scope:</span> {latest.scope}</p>
            <p><span className="text-dim">Non-goals:</span> {latest.non_goals}</p>
            <p><span className="text-dim">Outcomes:</span> {latest.outcomes.join('; ')}</p>
            <p><span className="text-dim">Measures:</span> {latest.success_measures.join('; ')}</p>
            {latest.open_questions.length > 0 && <p><span className="text-dim">Open questions:</span> {latest.open_questions.join('; ')}</p>}
            <p className="text-xs text-dim">By {latest.created_by}, {when(latest.created_at)}. A new brief creates a new version; the earlier one stays in history.</p>
          </div>
        )}
        <details open={!latest}>
          <summary className="cursor-pointer font-medium">{latest ? 'Write a new brief version' : 'Write the product brief'}</summary>
          <div className="mt-3"><BriefForm project={project} reload={briefs.reload} /></div>
        </details>
      </Panel>
      <Panel title="Requirements">
        <Problem retry={reqs.reload}>{reqs.error}</Problem>
        {!reqs.data && !reqs.error && <Loading what="Loading requirements" />}
        {reqs.data?.length === 0 && <Empty>No requirements have been recorded yet.</Empty>}
        <ul className="divide-y divide-line">
          {reqs.data?.map((r) => <RequirementRow key={r.id} req={r} reload={reqs.reload} />)}
        </ul>
        <details className="mt-4">
          <summary className="cursor-pointer font-medium">Add a requirement</summary>
          <form onSubmit={create} className="mt-3 space-y-3">
            <Field label="Title"><input name="title" required maxLength={200} /></Field>
            <Field label="Description"><textarea name="description" rows={2} maxLength={8000} /></Field>
            <div className="grid gap-3 md:grid-cols-3">
              <Field label="Kind"><select name="kind" defaultValue="functional"><option value="functional">Functional</option><option value="non_functional">Non-functional</option><option value="constraint">Constraint</option></select></Field>
              <Field label="Priority"><select name="priority" defaultValue="must"><option value="must">Must</option><option value="should">Should</option><option value="could">Could</option></select></Field>
              <Field label="Verification"><select name="verification_method" defaultValue="test"><option value="test">Test</option><option value="inspection">Inspection</option><option value="analysis">Analysis</option><option value="demonstration">Demonstration</option></select></Field>
            </div>
            <Field label="Source"><input name="source" maxLength={8000} placeholder="Product brief, regulation, owner" /></Field>
            <Problem>{add.error}</Problem>
            <button type="submit" className="btn-main" disabled={add.busy}>Add requirement</button>
          </form>
        </details>
      </Panel>
    </div>
  )
}

function RequirementRow({ req, reload }: { req: Requirement; reload: () => Promise<void> }) {
  const [editing, setEditing] = useState(false)
  const [adding, setAdding] = useState(false)
  const [retiring, setRetiring] = useState(false)
  const revise = useAction()
  const retire = useAction()
  const criterion = useAction()
  const save = revise.submit(async (f) => {
    await call(`/requirements/${req.id}`, 'PATCH', {
      title: f.title, description: f.description, kind: f.kind, priority: f.priority,
      verification_method: f.verification_method, source: f.source,
    })
    await reload()
    setEditing(false)
  })
  const add = criterion.submit(async (f) => {
    await call(`/requirements/${req.id}/acceptance-criteria`, 'POST', { text: f.text, verification_method: f.verification_method })
    await reload()
    setAdding(false)
  })
  const retireIt = retire.submit(async (f) => {
    await call(`/requirements/${req.id}/retire`, 'POST', { reason: f.reason })
    await reload()
  })
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium">{req.key} <span className="break-words">{req.title}</span></p>
          <p className="text-xs text-dim">Version {req.current_version}. {words(req.kind)}, {req.priority}, verified by {req.verification_method}.</p>
        </div>
        <Badge tone={tone(req.status)} open={req.status === 'proposed'}>{words(req.status)}</Badge>
      </div>
      <p className="mt-1 break-words text-sm">{req.description || 'No description yet.'}</p>
      {req.source && <p className="text-xs text-dim">Source: {req.source}</p>}
      <div className="mt-2">
        <p className="text-sm font-medium">Acceptance criteria</p>
        {req.acceptance_criteria.length === 0 ? <p className="text-sm text-dim">None yet.{req.priority === 'must' ? ' A must-have requirement needs one before the inception gate can pass.' : ''}</p> : (
          <ul className="mt-1 list-disc space-y-1 pl-5 text-sm marker:text-dim">
            {req.acceptance_criteria.map((c) => <li key={c.id} className="break-words"><Badge tone={tone(c.status)} open={c.status === 'proposed'}>{words(c.status)}</Badge> {c.text} <span className="text-dim">({c.verification_method})</span></li>)}
          </ul>
        )}
      </div>
      {req.versions.length > 1 && (
        <details className="mt-2 text-xs text-dim">
          <summary className="cursor-pointer">Version history ({req.versions.length})</summary>
          <ul className="mt-1 space-y-1 pl-4">{req.versions.map((v) => <li key={v.id}>Version {v.version}: {v.title}. {words(v.status)}. {when(v.created_at)}.</li>)}</ul>
        </details>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        {req.status !== 'retired' && <>
          <button type="button" className="btn" onClick={() => setAdding(!adding)}>{adding ? 'Close criterion form' : 'Add acceptance criterion'}</button>
          <button type="button" className="btn" onClick={() => setEditing(!editing)}>{editing ? 'Close edit form' : 'Revise requirement'}</button>
          <button type="button" className="btn" onClick={() => setRetiring(!retiring)}>{retiring ? 'Keep it' : 'Retire requirement'}</button>
        </>}
      </div>
      {retiring && req.status !== 'retired' && (
        <form onSubmit={retireIt} className="mt-2 space-y-2 rounded border border-line/70 p-3">
          <p className="text-sm text-dim">A retired requirement stays in the history. It cannot be taken back.</p>
          <Field label="Why is it retired?"><input name="reason" required maxLength={8000} /></Field>
          <Problem>{retire.error}</Problem>
          <button type="submit" className="btn-main" disabled={retire.busy}>Retire {req.key}</button>
        </form>
      )}
      {adding && (
        <form onSubmit={add} className="mt-2 space-y-2 rounded border border-line/70 p-3">
          <Field label="Acceptance criterion"><input name="text" required maxLength={8000} /></Field>
          <Field label="Verification method"><select name="verification_method" defaultValue="test"><option value="test">Test</option><option value="inspection">Inspection</option><option value="analysis">Analysis</option><option value="demonstration">Demonstration</option></select></Field>
          <Problem>{criterion.error}</Problem>
          <button type="submit" className="btn-main" disabled={criterion.busy}>Add criterion</button>
        </form>
      )}
      {editing && (
        <form onSubmit={save} className="mt-2 space-y-2 rounded border border-line/70 p-3">
          <p className="text-sm text-dim">Saving creates version {req.current_version + 1}. The earlier version stays in history. Acceptance criteria are copied and need approval again.</p>
          <Field label="Title"><input name="title" required maxLength={200} defaultValue={req.title} /></Field>
          <Field label="Description"><textarea name="description" rows={2} maxLength={8000} defaultValue={req.description} /></Field>
          <div className="grid gap-3 md:grid-cols-3">
            <Field label="Kind"><select name="kind" defaultValue={req.kind}><option value="functional">Functional</option><option value="non_functional">Non-functional</option><option value="constraint">Constraint</option></select></Field>
            <Field label="Priority"><select name="priority" defaultValue={req.priority}><option value="must">Must</option><option value="should">Should</option><option value="could">Could</option></select></Field>
            <Field label="Verification"><select name="verification_method" defaultValue={req.verification_method}><option value="test">Test</option><option value="inspection">Inspection</option><option value="analysis">Analysis</option><option value="demonstration">Demonstration</option></select></Field>
          </div>
          <Field label="Source"><input name="source" maxLength={8000} defaultValue={req.source} /></Field>
          <Problem>{revise.error}</Problem>
          <button type="submit" className="btn-main" disabled={revise.busy}>Save new version</button>
        </form>
      )}
    </li>
  )
}

function StoriesAndRisks({ project }: { project: Project }) {
  const stories = useLoad<Story[]>(`/projects/${project.id}/user-stories?include_history=true`)
  const risks = useLoad<Risk[]>(`/projects/${project.id}/risks`)
  const addStory = useAction()
  const createStory = addStory.submit(async (f) => {
    await call(`/projects/${project.id}/user-stories`, 'POST', {
      title: f.title, persona: f.persona, action: f.action, benefit: f.benefit, priority: f.priority,
    })
    await stories.reload()
  })
  const addRisk = useAction()
  const createRisk = addRisk.submit(async (f) => {
    await call(`/projects/${project.id}/risks`, 'POST', {
      title: f.title, description: f.description, likelihood: f.likelihood, impact: f.impact,
      mitigation: f.mitigation, owner_role: f.owner_role,
    })
    await risks.reload()
  })
  return (
    <div className="grid items-start gap-5 xl:grid-cols-2">
      <Panel title="User stories">
        <Problem retry={stories.reload}>{stories.error}</Problem>
        {!stories.data && !stories.error && <Loading what="Loading user stories" />}
        {stories.data?.length === 0 && <Empty>No user stories have been recorded yet.</Empty>}
        <ul className="divide-y divide-line">
          {stories.data?.map((s) => <StoryRow key={s.id} story={s} reload={stories.reload} />)}
        </ul>
        <details className="mt-4">
          <summary className="cursor-pointer font-medium">Add a user story</summary>
          <form onSubmit={createStory} className="mt-3 space-y-3">
            <Field label="Title"><input name="title" required maxLength={200} /></Field>
            <Field label="Persona"><input name="persona" required maxLength={120} /></Field>
            <Field label="Action"><textarea name="action" rows={2} required maxLength={8000} /></Field>
            <Field label="Benefit"><textarea name="benefit" rows={2} required maxLength={8000} /></Field>
            <Field label="Priority"><select name="priority" defaultValue="should"><option value="must">Must</option><option value="should">Should</option><option value="could">Could</option></select></Field>
            <Problem>{addStory.error}</Problem>
            <button type="submit" className="btn-main" disabled={addStory.busy}>Add story</button>
          </form>
        </details>
      </Panel>
      <Panel title="Risks">
        <Problem retry={risks.reload}>{risks.error}</Problem>
        {!risks.data && !risks.error && <Loading what="Loading risks" />}
        {risks.data?.length === 0 && <Empty>No risks have been recorded yet.</Empty>}
        <ul className="divide-y divide-line">
          {risks.data?.map((r) => <RiskRow key={r.id} risk={r} reload={risks.reload} />)}
        </ul>
        <details className="mt-4">
          <summary className="cursor-pointer font-medium">Add a risk</summary>
          <form onSubmit={createRisk} className="mt-3 space-y-3">
            <Field label="Title"><input name="title" required maxLength={200} /></Field>
            <Field label="Description"><textarea name="description" rows={2} maxLength={8000} /></Field>
            <div className="grid gap-3 md:grid-cols-2">
              <Field label="Likelihood"><select name="likelihood" defaultValue="medium"><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></Field>
              <Field label="Impact"><select name="impact" defaultValue="medium"><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></Field>
            </div>
            <Field label="Mitigation"><textarea name="mitigation" rows={2} maxLength={8000} /></Field>
            <Field label="Owner role"><input name="owner_role" maxLength={80} /></Field>
            <Problem>{addRisk.error}</Problem>
            <button type="submit" className="btn-main" disabled={addRisk.busy}>Add risk</button>
          </form>
        </details>
      </Panel>
    </div>
  )
}

function StoryRow({ story, reload }: { story: Story; reload: () => Promise<void> }) {
  const [revising, setRevising] = useState(false)
  const action = useAction()
  const save = action.submit(async (f) => {
    await call(`/user-stories/${story.id}`, 'PATCH', {
      title: f.title, persona: f.persona, action: f.action, benefit: f.benefit, priority: f.priority,
    })
    await reload()
    setRevising(false)
  })
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="min-w-0 font-medium">{story.key} <span className="break-words">{story.title}</span></p>
        <Badge tone={tone(story.status)} open={story.status === 'proposed'}>{words(story.status)}</Badge>
      </div>
      <p className="text-xs text-dim">Version {story.current_version}. {story.priority} priority.</p>
      <p className="mt-1 break-words text-sm">As a {story.persona}, I want to {story.action}, so that {story.benefit}.</p>
      {story.versions.length > 1 && (
        <details className="mt-1 text-xs text-dim"><summary className="cursor-pointer">Version history ({story.versions.length})</summary>
          <ul className="mt-1 space-y-1 pl-4">{story.versions.map((v) => <li key={v.id}>Version {v.version}: {v.title}. {when(v.created_at)}.</li>)}</ul>
        </details>
      )}
      <button type="button" className="btn mt-2" onClick={() => setRevising(!revising)}>{revising ? 'Close edit form' : 'Revise story'}</button>
      {revising && (
        <form onSubmit={save} className="mt-2 space-y-2 rounded border border-line/70 p-3">
          <Field label="Title"><input name="title" required maxLength={200} defaultValue={story.title} /></Field>
          <Field label="Persona"><input name="persona" required maxLength={120} defaultValue={story.persona} /></Field>
          <Field label="Action"><textarea name="action" rows={2} required maxLength={8000} defaultValue={story.action} /></Field>
          <Field label="Benefit"><textarea name="benefit" rows={2} required maxLength={8000} defaultValue={story.benefit} /></Field>
          <Field label="Priority"><select name="priority" defaultValue={story.priority}><option value="must">Must</option><option value="should">Should</option><option value="could">Could</option></select></Field>
          <Problem>{action.error}</Problem>
          <button type="submit" className="btn-main" disabled={action.busy}>Save new story version</button>
        </form>
      )}
    </li>
  )
}

function RiskRow({ risk, reload }: { risk: Risk; reload: () => Promise<void> }) {
  const [editing, setEditing] = useState(false)
  const [status, setStatus] = useState(risk.status), [impact, setImpact] = useState(risk.impact)
  const settled = (status !== risk.status || impact !== risk.impact) && (impact === 'high' ? status === 'accepted' || status === 'closed' : risk.impact === 'high')
  const action = useAction()
  const save = action.submit(async (f) => {
    // Only what changed: the server asks for a reason whenever a settled high risk is sent again.
    await call(`/risks/${risk.id}`, 'PATCH', Object.fromEntries(Object.entries(f).filter(([k, v]) => k === 'reason' || v !== risk[k as keyof Risk])))
    await reload()
    setEditing(false)
  })
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="min-w-0 font-medium">{risk.key} <span className="break-words">{risk.title}</span></p>
        <Badge tone={tone(risk.status)} open={risk.status === 'open'}>{words(risk.status)}</Badge>
      </div>
      <p className="text-xs text-dim">Likelihood {risk.likelihood}. Impact {risk.impact}.</p>
      {risk.description && <p className="mt-1 break-words text-sm">{risk.description}</p>}
      <p className="text-sm"><span className="text-dim">Mitigation:</span> {risk.mitigation || 'None recorded.'}</p>
      <p className="text-sm"><span className="text-dim">Owner:</span> {risk.owner_role || 'None recorded.'}</p>
      {risk.impact === 'high' && (!risk.mitigation || !risk.owner_role) && risk.status !== 'closed' && <p className="mt-1 text-sm text-warn">A high risk needs an owner and a mitigation before the inception gate can pass.</p>}
      {risk.reason && <p className="break-words text-sm"><span className="text-dim">Reason:</span> {risk.reason}</p>}
      <button type="button" className="btn mt-2" onClick={() => { setStatus(risk.status); setImpact(risk.impact); setEditing(!editing) }}>{editing ? 'Close risk form' : 'Update risk'}</button>
      {editing && (
        <form onSubmit={save} className="mt-2 space-y-2 rounded border border-line/70 p-3">
          <Field label="Title"><input name="title" required maxLength={200} defaultValue={risk.title} /></Field>
          <Field label="Description"><textarea name="description" rows={2} maxLength={8000} defaultValue={risk.description} /></Field>
          <div className="grid gap-3 md:grid-cols-2">
            <Field label="Likelihood"><select name="likelihood" defaultValue={risk.likelihood}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></Field>
            <Field label="Impact"><select name="impact" value={impact} onChange={(e) => setImpact(e.target.value)}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></Field>
          </div>
          <Field label="Mitigation"><textarea name="mitigation" rows={2} maxLength={8000} defaultValue={risk.mitigation} /></Field>
          <Field label="Owner role"><input name="owner_role" maxLength={80} defaultValue={risk.owner_role} /></Field>
          <Field label="Status"><select name="status" value={status} onChange={(e) => setStatus(e.target.value)}><option value="open">Open</option><option value="mitigated">Mitigated</option><option value="accepted">Accepted</option><option value="closed">Closed</option></select></Field>
          {settled && <Field label="Why is this high risk accepted, closed or lowered?"><textarea name="reason" rows={2} required maxLength={8000} /></Field>}
          <Problem>{action.error}</Problem>
          <button type="submit" className="btn-main" disabled={action.busy}>Save risk</button>
        </form>
      )}
    </li>
  )
}

function Architecture({ project }: { project: Project }) {
  const adrs = useLoad<Adr[]>(`/projects/${project.id}/adrs`)
  const action = useAction()
  const create = action.submit(async (f) => {
    const body = { title: f.title, context: f.context, decision: f.decision, consequences: f.consequences }
    await call(`/projects/${project.id}/adrs`, 'POST', f.key ? { ...body, key: f.key } : body)
    await adrs.reload()
  })
  const decide = (adr: Adr, accept: boolean) => action.run(async () => {
    await call(`/adrs/${adr.id}/decide`, 'POST', { accept, reason: accept ? 'Accepted by local user' : 'Rejected by local user' })
    await adrs.reload()
  })
  return (
    <div className="space-y-5">
      <Panel title="Architecture decision records">
        <Problem retry={adrs.reload}>{adrs.error}</Problem>
        {!adrs.data && !adrs.error && <Loading what="Loading architecture decisions" />}
        {adrs.data?.length === 0 && <Empty>No architecture decisions have been recorded yet.</Empty>}
        <ul className="divide-y divide-line">
          {adrs.data?.map((a) => (
            <li key={a.id} className="py-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <p className="min-w-0 font-medium">{a.key} <span className="break-words">{a.title}</span></p>
                <Badge tone={tone(a.status)} open={a.status === 'proposed'}>{words(a.status)}</Badge>
              </div>
              <p className="text-xs text-dim">Version {a.version}. Created by {a.created_by}, {when(a.created_at)}.</p>
              <p className="mt-1 break-words text-sm"><span className="text-dim">Context:</span> {a.context}</p>
              <p className="break-words text-sm"><span className="text-dim">Decision:</span> {a.decision}</p>
              <p className="break-words text-sm"><span className="text-dim">Consequences:</span> {a.consequences}</p>
              {a.decided_by && <p className="text-xs text-dim">Decided by {a.decided_by}, {when(a.decided_at!)}.</p>}
              {a.status === 'proposed' && (
                <div className="mt-2 flex gap-2">
                  <button type="button" className="btn-main" disabled={action.busy} onClick={() => decide(a, true)}>Accept decision</button>
                  <button type="button" className="btn" disabled={action.busy} onClick={() => decide(a, false)}>Reject decision</button>
                </div>
              )}
            </li>
          ))}
        </ul>
        <Problem>{action.error}</Problem>
      </Panel>
      <Panel title="New architecture decision">
        <form onSubmit={create} className="space-y-3">
          <div className="grid gap-3 md:grid-cols-[12rem_minmax(0,1fr)]">
            <Field label="Key" hint="Leave empty for next ADR number"><input name="key" maxLength={24} pattern="[A-Z][A-Z0-9_-]*" placeholder="ADR-001" /></Field>
            <Field label="Title"><input name="title" required maxLength={200} /></Field>
          </div>
          <Field label="Context"><textarea name="context" rows={2} required maxLength={8000} /></Field>
          <Field label="Decision"><textarea name="decision" rows={2} required maxLength={8000} /></Field>
          <Field label="Consequences"><textarea name="consequences" rows={2} required maxLength={8000} /></Field>
          <Problem>{action.error}</Problem>
          <button type="submit" className="btn-main" disabled={action.busy}>Add decision record</button>
        </form>
      </Panel>
    </div>
  )
}

function Milestones({ project }: { project: Project }) {
  const list = useLoad<Milestone[]>(`/projects/${project.id}/milestones`)
  const action = useAction()
  const create = action.submit(async (f) => {
    await call(`/projects/${project.id}/milestones`, 'POST', {
      name: f.name, description: f.description, stage_code: f.stage_code || null,
    })
    await list.reload()
  })
  return (
    <div className="space-y-5">
      <Panel title="Milestones">
        <Problem retry={list.reload}>{list.error}</Problem>
        {!list.data && !list.error && <Loading what="Loading milestones" />}
        {list.data?.length === 0 && <Empty>No milestones have been planned yet.</Empty>}
        <ul className="divide-y divide-line">
          {list.data?.map((m) => (
            <li key={m.id} className="py-3">
              <p className="break-words font-medium">{m.name}</p>
              <p className="text-xs text-dim">{stageName(m.stage_code)}.</p>
              {m.description && <p className="mt-1 break-words text-sm">{m.description}</p>}
              <label className="mt-2 inline-flex items-center gap-2 text-sm text-dim">
                Status
                <select aria-label={`Status of ${m.name}`} value={m.status} onChange={(e) => void action.run(async () => {
                  await call(`/milestones/${m.id}`, 'PATCH', { status: e.target.value })
                  await list.reload()
                })}>
                  <option value="planned">Planned</option><option value="active">Active</option><option value="done">Done</option><option value="blocked">Blocked</option>
                </select>
              </label>
            </li>
          ))}
        </ul>
        <Problem>{action.error}</Problem>
      </Panel>
      <Panel title="New milestone">
        <form onSubmit={create} className="space-y-3">
          <Field label="Name"><input name="name" required maxLength={200} /></Field>
          <Field label="Description"><textarea name="description" rows={2} maxLength={8000} /></Field>
          <Field label="Stage"><select name="stage_code" defaultValue=""><option value="">Any stage</option>{STAGES.map(([code, name]) => <option key={code} value={code}>{name}</option>)}</select></Field>
          <Problem>{action.error}</Problem>
          <button type="submit" className="btn-main" disabled={action.busy}>Add milestone</button>
        </form>
      </Panel>
    </div>
  )
}

/** Software and hybrid project views. Engineering projects never mount this. */
export function SdlcWorkspace({ project }: { project: Project }) {
  const [tab, setTab] = useState('lifecycle')
  return (
    <Tabs label="Software lifecycle" value={tab} onChange={setTab} tabs={[
      { id: 'lifecycle', label: 'Lifecycle', content: <LifecycleTab project={project} /> },
      { id: 'requirements', label: 'Brief and requirements', content: <RequirementsPanel project={project} /> },
      { id: 'stories', label: 'Stories and risks', content: <StoriesAndRisks project={project} /> },
      { id: 'architecture', label: 'Architecture', content: <Architecture project={project} /> },
      { id: 'milestones', label: 'Milestones', content: <Milestones project={project} /> },
      { id: 'changes', label: 'Code changes', content: <CodeChanges project={project} /> },
      { id: 'runs', label: 'Test runs', content: <TestRuns project={project} /> },
      { id: 'releases', label: 'Inspections and releases', content: <Releases project={project} /> },
    ]} />
  )
}
