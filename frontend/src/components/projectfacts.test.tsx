import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { WorkProvider } from '../work'
import { ProjectFacts } from './ProjectFacts'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

test('shows live work and links to decisions without any button', async () => {
  const task = { key: 'T', description: '', acceptance: '', attempts: 1, note: '', needs: [], started_at: null, finished_at: null }
  const at = '2026-01-01T00:00:00Z'
  const work = [{ id: 'p1', name: 'Waterer', status: 'DESIGNING', updated_at: at,
    tasks: [{ ...task, id: 't1', agent: 'planner', title: 'Plan', status: 'succeeded' }, { ...task, id: 't2', agent: 'embedded_engineer', title: 'Write firmware', status: 'running' }],
    results: [{ id: 'r1', task_id: 't1', type: 'EngineeringPlan', version: 2, author: 'planner', state: 'proposed', created_at: at, needs_decision: true }] }]
  vi.stubGlobal('fetch', vi.fn(async (url: string) => Response.json(url === '/api/work' ? work : url === '/api/agents' ? [{ id: 'embedded_engineer', name: 'Embedded Engineer' }]
    : { approvals: [{ id: 'h', project_id: 'p1', project_name: 'Waterer', kind: 'upload', outcome: 'pending', expires_at: at }] })))
  render(<WorkProvider><ProjectFacts id="p1" /></WorkProvider>)
  await screen.findByText('1 of 2 tasks done')
  await screen.findByText('Embedded Engineer')
  expect(screen.getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['#/projects/p1', '#/projects/p1', '#/safety', '#/workspace/p1/r1'])
  expect(screen.queryByRole('button')).toBeNull()
})
