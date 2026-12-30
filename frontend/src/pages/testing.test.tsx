import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Artifact } from '../api'
import { WorkProvider } from '../work'
import { ArtifactPanel } from './Results'
import { outcomes, Testing } from './Testing'

const at = '2026-01-01T00:00:00Z'
const made = (type: string, content: unknown, more = {}) => ({ id: type, task_id: 't1', type, version: 1, author: 'x', model: 'm', state: 'proposed', created_at: at, needs_decision: false, decision: null, content, ...more }) as unknown as Artifact
const check = (result: string) => ({ name: result, result, detail: '' })
const report = made('TestReport', { logic_tests: [{ name: 'a', passed: true }, { name: 'b', passed: true }], not_tested: ['The pump'], bench_tests: [{ do: 'Measure', expect: '3.3 V', result: 'not done' }, { do: 'Watch', expect: 'No leak', result: 'not done' }] })
const simulation = made('SimulationReport', {
  scenarios: [{ properties: [{ name: 'x', passed: true }, { name: 'y', passed: false }] }], not_simulated: ['The sensor'],
  circuit: { status: 'ran', tool: 'ngspice 44', summary: 'Generic parts.', checks: [check('pass'), check('warn')], not_modelled: [] },
  kicad: { status: 'not_checked', tool: '', summary: 'No KiCad.', violations: [], limits: [] },
})
const audit = made('AuditReport', { checks: [check('fail')], requirements: [{ id: 'R1', text: 'Dry', verdict: 'needs_physical_test', reason: 'Not run' }], concerns: [], conclusion: 'Do not build.' })
const task = { id: 't1', key: 'T1', agent: 'test_engineer', title: 'Test', description: '', acceptance: '', status: 'succeeded', attempts: 1, note: '', needs: [], started_at: null, finished_at: null }
const bench = [{ item: 0, result: 'passed', note: 'Good now', at }, { item: 0, result: 'failed', note: 'Was 0 V', at }]
let answers: Record<string, unknown>
beforeEach(() => {
  const p = { id: 'p1', name: 'Waterer', status: 'TESTING', updated_at: at, tasks: [task, { ...task, id: 't2', agent: 'simulation_engineer', title: 'Simulate', status: 'failed', note: 'The files changed' }], results: [report] }
  answers = {
    '/api/work': [p, { ...p, id: 'p2', name: 'Arm', tasks: [task] }, { ...p, id: 'p3', name: 'New', tasks: [], results: [] }], '/api/hardware/approvals': { approvals: [] },
    '/api/projects/p1/artifacts': [report, simulation, audit, { ...report, id: 'old', version: 0 }], '/api/projects/p2/artifacts': [],
    '/api/artifacts/TestReport/bench-results': bench, '/api/artifacts/old/bench-results': [],
  }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => Response.json(answers[url] ?? { detail: 'Not found' }, { status: url in answers ? 200 : 404 })))
})
afterEach(cleanup)

test('every kind of check has its plain name, its counts and what was not covered', () => {
  expect(outcomes(simulation)).toMatchObject([
    { kind: 'Firmware logic on this PC', passed: 1, failed: 1, open: ['The sensor'] },
    { kind: 'Circuit simulation (ngspice)', tool: 'ngspice 44', ran: true, passed: 1, look: 1, failed: 0 }, { kind: 'Rule check', ran: false },
  ])
  expect(outcomes(audit)).toMatchObject([{ kind: 'Paper audit', failed: 1, open: ['R1 Dry: Not run'] }])
  expect(outcomes(made('EnergyCalculation', { calculations: [{ name: 'Battery', checks: [{ verdict: 'pass' }, { verdict: 'fail' }] }], not_covered: ['Heat'], open_questions: [] }))).toMatchObject([{ kind: 'Formula', passed: 1, failed: 1, open: ['Heat'] }])
  expect(outcomes(made('SimulationReport', {}))).toEqual([]) // an old report without these parts
  expect(outcomes(made('DocumentSet', {}))).toEqual([])
})

test('the sorting machine shows its own firmware and its scenarios in the digital twin', async () => {
  const twin = made('SimulationReport', {
    family: 'microfactory', simulated_logic: 'It is no test of a real machine.', findings: [], adapted: ['Pressed twice'], not_simulated: ['No board took part'],
    scenarios: [{ id: 'F06', name: 'Belt stalled', expect: 'Stop', passed: true, checks: [{ name: 'The belt stands still', passed: true }], codes: ['E_STALL'], noticed_after_s: 0.4 }],
    circuit: { status: 'not_run', tool: '', summary: 'No circuit was simulated here.', checks: [], assumptions: [], not_modelled: [] }, kicad: { status: 'not_checked', tool: '', summary: 'No KiCad.', files: [], help: '', violations: [], limits: [] },
  })
  expect(outcomes(twin)[0]).toMatchObject({ passed: 1, failed: 0, text: '1 situations in the digital twin.', open: ['No board took part'] })
  render(<ArtifactPanel a={twin} decided={async () => {}} />)
  expect((await screen.findByText('E_STALL')).closest('tr')!.textContent).toMatch(/Belt stalled.*1 held.*0.4 s/)
  expect(screen.queryByText(/soil/)).toBeNull()
  cleanup()
  render(<ArtifactPanel a={made('FirmwarePackage', {
    family: 'microfactory', firmware_version: '1.0.0', protocol: 1, board: 'esp32dev', pins: { PIN_ENTRY: 36 }, notes: ['Never ran on a board'], numbers: [{ name: 'STEP_MS', value: 10, unit: 'ms', source: 'The design' }],
    fault_codes: [{ code: 'E_JAM', meaning: 'It did not arrive', action: 'Clear the belt' }], limits: { belt_speed_mm_s: 120, host_silence_ms: 1000, questions_to_the_camera: 3, sure_percent: 70, supply_low_mv: 10800, supply_high_mv: 13200, why: 'Design numbers' },
    build: { tool: 'PlatformIO', seconds: 120, ram: [1, 10], flash: [1, 10], binary: 'firmware.bin', binary_bytes: 5, binary_sha256: 'ab' },
  })} decided={async () => {}} />)
  expect((await screen.findByText('E_JAM')).closest('tr')!.textContent).toContain('Clear the belt')
  expect(screen.getByText(/120 mm a second/)).toBeTruthy()
  expect(screen.queryByText(/watering/)).toBeNull()
})

test('the page shows results, failed tasks and bench reports, and only a bench report is green', async () => {
  render(<WorkProvider><Testing /></WorkProvider>)
  expect((await screen.findAllByText('Bench, reported by you')).length).toBe(2)
  expect(screen.getByText('The files changed')).toBeTruthy()
  expect(screen.getByText('You reported 1 of 2 steps. Earlier reports that failed: 1.')).toBeTruthy()
  expect(screen.getByText('Older versions (1)')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Audit report, version 1' }).getAttribute('href')).toBe('#/workspace/p1/AuditReport')
  expect(screen.getAllByText(/^\d+ passed$/).filter((x) => x.className.includes('text-good')).map((x) => x.closest('li')!.textContent)).toEqual([expect.stringContaining('Bench, reported by you')])
  expect(screen.queryByRole('heading', { name: 'New' })).toBeNull()
  fireEvent.change(screen.getByLabelText('Project'), { target: { value: 'p2' } })
  expect(screen.queryByText('Paper audit')).toBeNull()
  expect(await screen.findByText('Nothing was simulated or tested yet.')).toBeTruthy()
})

test('no project with a plan, and a list that does not load', async () => {
  answers['/api/work'] = []
  render(<WorkProvider><Testing /></WorkProvider>)
  expect(await screen.findByText(/No project has a plan yet/)).toBeTruthy()
  cleanup()
  delete answers['/api/work']
  render(<WorkProvider><Testing /></WorkProvider>)
  expect((await screen.findByRole('alert')).textContent).toContain('Not found')
})

test('the test report shows every bench report next to its step', async () => {
  render(<ArtifactPanel a={report} decided={async () => {}} />)
  const row = (await screen.findByText(/Good now/)).closest('tr')!
  expect(within(row).getByText('Measure')).toBeTruthy()
  expect(within(row).getByText(/Reported by you.*Was 0 V/)).toBeTruthy()
  expect(screen.getByText('Nothing yet').closest('tr')!.textContent).toContain('Watch')
})
