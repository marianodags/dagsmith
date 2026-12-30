import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import type { Artifact } from '../api'
import { ArtifactPanel } from './Results'
import { outcomes } from './Testing'

afterEach(cleanup)
const made = (content: unknown) => ({ id: 'a', task_id: 't', type: 'AuditReport', version: 1, author: 'x', model: 'fixed rules, no AI model', state: 'problems_found', created_at: '2026-01-01T00:00:00Z', needs_decision: false, decision: null, content }) as unknown as Artifact
const line = { method: ['simulation'], level: 'simulated', evidence: ['e1'], completeness: { needed: 2, found: 1, missing: ['the firmware'] } }
const base = { checks: [], concerns: [], conclusion: 'Nothing is physically verified' }
const now = made({
  ...base, reviewer: 'own rules, version 1', ai_review: { done: false, model: '', reason: 'AI review not done: offline' },
  evidence: [{ id: 'e1', name: 'Twin run', result: 'pass', detail: '17 of 17', method: 'simulation', level: 'simulated', source: { artifact: 'SimulationReport', version: 3, sha256: 'abcdef0123456789ff' } }],
  requirements: [{ ...line, id: 'R1', text: 'Sorts by color', verdict: 'PASS', reason: 'It sorted' }, { ...line, id: 'R2', text: 'Takes pictures', verdict: 'BLOCKED', reason: 'Waits for T6' }],
  safety: [{ ...line, id: 'estop', name: 'Physical emergency stop', verdict: 'NOT TESTED', reason: 'Press it on the bench' }, { ...line, id: 'power', name: 'Power comes back', verdict: 'FAIL', reason: 'The belt starts' }],
})
const show = (a: Artifact) => render(<ArtifactPanel a={a} decided={async () => {}} />)

test('every requirement shows its verdict and opens its evidence', () => {
  show(now)
  const r2 = within(screen.getByRole('region', { name: 'Requirements' })).getByText('Takes pictures', { exact: false }).closest('details')!
  expect(r2.open).toBe(false)
  expect(within(r2).getByText('BLOCKED').closest('summary')).toBeTruthy()
  expect(r2.textContent).toMatch(/Waits for T6.*Evidence found: 1 of 2. Missing: the firmware.*Twin run.*SimulationReport version 3/)
  expect(screen.getByRole('note', { name: 'AI review' }).textContent).toMatch(/AI review not done: offline/)
})

test('a failed protection is open at once and stays apart from the real stop', () => {
  show(now)
  const part = within(screen.getByRole('region', { name: 'Protections' }))
  expect(part.getByText('Power comes back').closest('details')!.open).toBe(true)
  expect(within(part.getByText('Physical emergency stop').closest('details')!).getByText('NOT TESTED')).toBeTruthy()
  expect(outcomes(now)[0].open).toEqual(['R2 Takes pictures: Waits for T6', 'Physical emergency stop: Press it on the bench', 'Power comes back: The belt starts'])
})

test('a report from before the rules is still shown as an opinion', () => {
  show(made({ ...base, requirements: [{ id: 'R1', text: 'Dry', verdict: 'not_covered', reason: 'Nothing does it' }] }))
  expect(screen.getByText('Not covered')).toBeTruthy()
  expect(screen.getByText("Requirements, in the AI model's opinion")).toBeTruthy()
})
