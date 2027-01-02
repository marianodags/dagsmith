import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Project } from '../api'
import { SdlcWorkspace, type SdlcOverview } from './Sdlc'

const project: Project = {
  id: 'p1', name: 'Watering app', description: 'Water plants', status: 'IDEA', disciplines: [],
  lifecycle_type: 'software', project_type: 'web_app', folder: 'C:/x', created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
}

const stage = (over: Partial<SdlcOverview['stages'][number]> = {}) => ({
  id: 'v-inception', project_id: 'p1', stage_code: 'INCEPTION', name: 'Inception and requirements',
  workstream: 'software', visit_no: 1, status: 'planned', entered_at: null, exited_at: null,
  entered_via_transition_id: null, latest_gate: null, gate_stale: false, evidence: 'seen-1', ...over,
})

const requirement = {
  id: 'r1', project_id: 'p1', key: 'REQ-001', current_version: 1, status: 'proposed',
  created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z', version: 1,
  title: 'Scheduled watering', description: 'The pump runs on schedule.', kind: 'functional', priority: 'must',
  verification_method: 'test', source: 'Brief', created_by: 'local user', acceptance_criteria: [{
    id: 'c1', requirement_version_id: 'rv1', requirement_version: 1, text: 'Pump turns on within 5 s',
    verification_method: 'test', status: 'proposed', created_by: 'local user', created_at: '2026-01-01T00:00:00Z',
  }], versions: [],
}

const answers: Record<string, unknown> = {
  '/api/projects/p1/sdlc': {
    lifecycle_type: 'software', project_type: 'web_app', stages: [stage()], requirements: [requirement], brief: null,
    summary: { stages_total: 10, stages_passed: 0, requirements_total: 1, requirements_approved: 0,
      must_without_criteria: 1, verified_requirements: 0, stale_gates: 0 },
    open_gaps: ['Product brief has not been written.'],
  } satisfies SdlcOverview,
  '/api/projects/p1/product-briefs': [],
  '/api/projects/p1/requirements?include_history=true': [requirement],
  '/api/projects/p1/user-stories?include_history=true': [],
  '/api/projects/p1/risks': [],
  '/api/projects/p1/adrs': [],
  '/api/projects/p1/milestones': [],
}

const calls: { url: string; init?: RequestInit }[] = []
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
  calls.push({ url, init })
  if (init?.method && init.method !== 'GET') return Response.json({}, { status: 200 })
  if (url in answers) return Response.json(answers[url], { status: 200 })
  return Response.json({ detail: 'Not found' }, { status: 404 })
})

beforeEach(() => { calls.length = 0; fetchMock.mockClear(); vi.stubGlobal('fetch', fetchMock) })
afterEach(cleanup)

test('shows lifecycle support and stored visit history on request', async () => {
  const original = answers['/api/projects/p1/sdlc'] as SdlcOverview
  answers['/api/projects/p1/sdlc'] = { ...original, stages: [stage({ status: 'active' })] }
  answers['/api/projects/p1/sdlc/plan'] = {
    workstreams: { software: [{ stage: 'DEPLOYMENT', support: 'record_only', entry: 'After release', records: [], validation: 'No evaluator', approval: 'Unavailable', exit: 'Unavailable' }] },
    proposed: [{ stage: 'SIMULATION', current_stage: null }], note: 'Planning references only.',
  }
  answers['/api/stage-visits/v-inception/history'] = { gates: [{ gate_code: 'INCEPTION_GATE', outcome: 'failed', created_by: 'local user', created_at: '2026-01-01T00:00:00Z', criteria: [], evaluator_version: 'v1' }], transitions: [] }
  render(<SdlcWorkspace project={project} />)
  fireEvent.click(await screen.findByText('Inspect gates and proposed stages'))
  expect(await screen.findByText('DEPLOYMENT · Record only')).toBeTruthy()
  expect(screen.getByText('SIMULATION · Planned')).toBeTruthy()
  fireEvent.click(screen.getByText('Gate and transition history'))
  expect(await screen.findByText(/INCEPTION_GATE · failed/)).toBeTruthy()
  answers['/api/projects/p1/sdlc'] = original
})

test('handoff download requests the selected project and shows export errors', async () => {
  render(<SdlcWorkspace project={project} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Download handoff' }))
  expect(await screen.findByText('Not found')).toBeTruthy()
  expect(calls.some((c) => c.url === '/api/projects/p1/sdlc/handoff')).toBe(true)
})

test('software lifecycle overview shows gaps and starts the first stage', async () => {
  render(<SdlcWorkspace project={project} />)
  expect(await screen.findByText('Product brief has not been written.')).toBeTruthy()
  expect(screen.getByText(/Inception and requirements/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Start stage' }))
  await vi.waitFor(() => expect(calls.some((c) => c.url === '/api/projects/p1/sdlc' && c.init?.method === 'GET'
    && calls.indexOf(c) > calls.findIndex((x) => x.init?.method === 'POST'))).toBe(true))
  const post = calls.find((c) => c.url === '/api/stage-visits/v-inception/start')
  expect(post?.init?.method).toBe('POST')
})

test('gate evaluation requires explicit checkboxes and sends the human decision', async () => {
  answers['/api/projects/p1/sdlc'] = {
    ...(answers['/api/projects/p1/sdlc'] as SdlcOverview),
    stages: [stage({ status: 'active', entered_at: '2026-01-01T00:00:00Z' })],
  }
  render(<SdlcWorkspace project={project} />)
  const qa = await screen.findByLabelText('QA review confirmed by me')
  const approve = screen.getByLabelText('I approve this baseline or gate')
  fireEvent.click(qa)
  fireEvent.click(approve)
  fireEvent.change(screen.getByLabelText('Reason or note'), { target: { value: 'baseline accepted' } })
  fireEvent.click(screen.getByRole('button', { name: 'Evaluate gate' }))
  await vi.waitFor(() => {
    const post = calls.find((c) => c.url === '/api/stage-visits/v-inception/evaluate-gate')
    expect(post?.init?.method).toBe('POST')
    expect(JSON.parse(post!.init!.body as string)).toEqual({ approve: true, qa_reviewed: true, reason: 'baseline accepted', evidence: 'seen-1' })
  })
})

test('brief and requirements tab shows the brief form and existing requirements', async () => {
  render(<SdlcWorkspace project={project} />)
  fireEvent.click(await screen.findByRole('tab', { name: 'Brief and requirements' }))
  expect(await screen.findByText('REQ-001')).toBeTruthy()
  expect(screen.getByText(/Pump turns on within 5 s/)).toBeTruthy()
  const panel = screen.getByRole('heading', { name: 'Product brief' }).closest('section')!
  fireEvent.change(within(panel).getByLabelText('Problem statement'), { target: { value: 'Plants dry out' } })
  fireEvent.change(within(panel).getByLabelText(/Outcomes/), { target: { value: 'Watering on schedule' } })
  fireEvent.change(within(panel).getByLabelText(/Success measures/), { target: { value: 'No missed schedule' } })
  fireEvent.change(within(panel).getByLabelText('Scope'), { target: { value: 'Browser schedule' } })
  fireEvent.change(within(panel).getByLabelText('Non-goals'), { target: { value: 'Weather prediction' } })
  fireEvent.click(within(panel).getByRole('button', { name: 'Save product brief' }))
  await vi.waitFor(() => {
    const post = calls.find((c) => c.url === '/api/projects/p1/product-briefs' && c.init?.method === 'POST')
    expect(JSON.parse(post!.init!.body as string)).toMatchObject({
      problem: 'Plants dry out', outcomes: ['Watering on schedule'], success_measures: ['No missed schedule'],
      scope: 'Browser schedule', non_goals: 'Weather prediction',
    })
  })
})

test('revising a requirement sends a new version through PATCH and keeps the key', async () => {
  render(<SdlcWorkspace project={project} />)
  fireEvent.click(await screen.findByRole('tab', { name: 'Brief and requirements' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Revise requirement' }))
  const card = screen.getByText('REQ-001').closest('li')!
  fireEvent.change(within(card).getByLabelText('Description'), { target: { value: 'The pump runs at the local time.' } })
  fireEvent.click(within(card).getByRole('button', { name: 'Save new version' }))
  await vi.waitFor(() => {
    const patch = calls.find((c) => c.url === '/api/requirements/r1' && c.init?.method === 'PATCH')
    expect(JSON.parse(patch!.init!.body as string)).toMatchObject({ description: 'The pump runs at the local time.' })
  })
})

test('stories, risks, architecture and milestones tabs load their own records', async () => {
  render(<SdlcWorkspace project={project} />)
  fireEvent.click(await screen.findByRole('tab', { name: 'Stories and risks' }))
  expect(await screen.findByText('No user stories have been recorded yet.')).toBeTruthy()
  expect(screen.getByText('No risks have been recorded yet.')).toBeTruthy()
  fireEvent.click(screen.getByRole('tab', { name: 'Architecture' }))
  expect(await screen.findByText('No architecture decisions have been recorded yet.')).toBeTruthy()
  fireEvent.click(screen.getByRole('tab', { name: 'Milestones' }))
  expect(await screen.findByText('No milestones have been planned yet.')).toBeTruthy()
})

test('a stale gate can be reopened but not passed on, and an open later stage can return', async () => {
  const overview = answers['/api/projects/p1/sdlc'] as SdlcOverview
  answers['/api/projects/p1/sdlc'] = { ...overview, stages: [stage({ status: 'passed', gate_stale: true }), stage({ id: 'v2', stage_code: 'PLANNING', name: 'Planning' })] }
  render(<SdlcWorkspace project={project} />)
  const reopen = await screen.findByRole('button', { name: 'Reopen and check again' })
  expect(screen.queryByRole('button', { name: /Move forward/ })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Start stage' })).toBeNull()
  fireEvent.click(reopen)
  await vi.waitFor(() => expect(JSON.parse(calls.find((c) => c.url === '/api/stage-visits/v-inception/transition')!.init!.body as string)).toMatchObject({ kind: 'reopen', target_stage: 'INCEPTION' }))
  cleanup()
  answers['/api/projects/p1/sdlc'] = { ...overview, stages: [stage({ status: 'passed' }), stage({ id: 'v2', stage_code: 'PLANNING', name: 'Planning', status: 'active' })] }
  render(<SdlcWorkspace project={project} />)
  fireEvent.change(await screen.findByLabelText('Return to an earlier stage'), { target: { value: 'INCEPTION' } })
  fireEvent.click(screen.getByRole('button', { name: 'Return' }))
  await vi.waitFor(() => expect(JSON.parse(calls.find((c) => c.url === '/api/stage-visits/v2/transition')!.init!.body as string)).toMatchObject({ kind: 'return', target_stage: 'INCEPTION' }))
  answers['/api/projects/p1/sdlc'] = overview
})

test('closing a high risk asks why, and other edits send only what changed', async () => {
  answers['/api/projects/p1/risks'] = [{ id: 'k1', project_id: 'p1', key: 'RISK-001', title: 'Fire', description: '', likelihood: 'low', impact: 'high',
    mitigation: 'Fuse', owner_role: 'Electronics', status: 'open', reason: '', created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' }]
  render(<SdlcWorkspace project={project} />)
  fireEvent.click(await screen.findByRole('tab', { name: 'Stories and risks' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Update risk' }))
  const card = screen.getByText('RISK-001').closest('li')!
  const sent = () => calls.filter((c) => c.url === '/api/risks/k1' && c.init?.method === 'PATCH').map((c) => JSON.parse(c.init!.body as string))
  expect(within(card).queryByLabelText(/Why/)).toBeNull()
  fireEvent.change(within(card).getByLabelText('Mitigation'), { target: { value: 'Fuse and case' } })
  fireEvent.click(within(card).getByRole('button', { name: 'Save risk' }))
  await vi.waitFor(() => expect(sent()).toEqual([{ mitigation: 'Fuse and case' }]))
  fireEvent.click(await within(card).findByRole('button', { name: 'Update risk' }))
  fireEvent.change(within(card).getByLabelText('Status'), { target: { value: 'closed' } })
  fireEvent.change(within(card).getByLabelText(/Why/), { target: { value: 'The heater was removed' } })
  fireEvent.click(within(card).getByRole('button', { name: 'Save risk' }))
  await vi.waitFor(() => expect(sent()[1]).toEqual({ status: 'closed', reason: 'The heater was removed' }))
  answers['/api/projects/p1/risks'] = []
})
