import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { Task } from '../api'
import { TaskRow } from '../pages/Plan'
import { Abilities } from './Abilities'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const skill = (id: string, name: string, more = {}) => ({ id, name, agent: 'embedded_engineer', operations: ['build'], machines: [], tools: [], inputs: [], output: 'FirmwarePackage', validated_by: 'Compiler', maturity: 4, tests: ['test_x.py'], limits: 'never loads a board', otherwise: '', ...more })

test('abilities show their limits, and missing ones are named', async () => {
  const body = { levels: ['Planned', 'a', 'b', 'c', 'Integration tested', 'd', 'Real-world validated'], machines: { sorter: 'the sorting machine' }, skills: [skill('f', 'Controller firmware', { machines: ['sorter'] }), skill('c', 'Fuse sums')],
    gaps: [{ project_id: 'p', project: 'Rocket', task: 'T6', title: 'x', agent: 'embedded_engineer', ability: 'Controller firmware for a rocket', works_for: [], otherwise: 'Do it by hand' }] }
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })))
  render(<Abilities />)
  expect(await screen.findByText('Controller firmware')).toBeTruthy()
  expect(screen.getAllByText('4 of 6: Integration tested')).toHaveLength(2)
  expect(screen.getByRole('region', { name: 'Missing abilities' }).textContent).toContain('Controller firmware for a rocket')
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'fuse' } })
  expect(screen.queryByText('Controller firmware')).toBeNull()
  expect(screen.getByText('Fuse sums')).toBeTruthy()
})

test('a failed task says what kind of trouble it is and what helps', () => {
  const t = { id: '1', key: 'T6', agent: 'embedded_engineer', title: 'Firmware', description: '', acceptance: '', status: 'blocked', attempts: 1, note: 'Dagsmith cannot do this yet', needs: [], started_at: null, finished_at: null,
    failure: { kind: 'missing_ability', name: 'Dagsmith cannot do this yet', passing: false, advice: 'This needs new code in Dagsmith', at: '', build: { ability: 'x', works_for: [], otherwise: 'Do it by hand' } } } as Task
  render(<TaskRow t={t} retry={async () => {}} />)
  expect(screen.getByText(/This needs new code/).textContent).toContain('Do it by hand')
  expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull()
})
