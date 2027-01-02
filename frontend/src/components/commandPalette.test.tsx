import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { ProjectWork, Task } from '../api'
import { CommandPalette, filterCommands, paletteCommands } from './CommandPalette'

const project = (id: string, name: string, tasks: Partial<Task>[] = []): ProjectWork => ({
  id, name, status: 'PLANNING', updated_at: '2026-01-01T00:00:00Z',
  tasks: tasks.map((task, i) => ({
    id: `${id}-t${i}`, key: `T${i}`, agent: 'planner', title: 'A task', description: '', acceptance: '', status: 'running', attempts: 1, note: '',
    needs: [], started_at: null, finished_at: null, ...task,
  })),
  results: [],
})

afterEach(() => { cleanup(); location.hash = '' })

test('the palette lists pages, projects and only active, failed or blocked tasks', () => {
  const commands = paletteCommands([project('p1', 'Balance bot', [
    { title: 'Running task', status: 'running' },
    { title: 'Failed task', status: 'failed' },
    { title: 'Blocked task', status: 'blocked' },
    { title: 'Finished task', status: 'succeeded' },
  ])])
  expect(commands.filter((c) => c.group === 'Tasks').map((c) => c.label)).toEqual(['Running task', 'Failed task', 'Blocked task'])
  expect(commands.filter((c) => c.group === 'Navigate').length).toBe(14)
  expect(new Set(commands.map((c) => c.group))).toEqual(new Set(['Navigate', 'Projects', 'Tasks']))
})

test('filtering needs every word and matches hint or keywords', () => {
  const commands = paletteCommands([project('p1', 'Balance bot')])
  expect(filterCommands(commands, 'balance project').map((c) => c.label)).toEqual(['Balance bot'])
  expect(filterCommands(commands, 'Nothing like this').length).toBe(0)
  expect(filterCommands(commands, '').length).toBeGreaterThan(0)
})

test('arrow keys move the choice and Enter opens it', () => {
  const onClose = vi.fn()
  render(<CommandPalette open projects={[project('p1', 'Balance bot')]} onClose={onClose} />)
  const input = screen.getByRole('combobox', { name: 'Search commands, projects and tasks' })
  fireEvent.change(input, { target: { value: 'projects' } })
  fireEvent.keyDown(input, { key: 'ArrowDown' })
  const chosen = screen.getAllByRole('option').find((option) => option.getAttribute('aria-selected') === 'true')
  expect(chosen?.textContent).toContain('Projects')
  fireEvent.keyDown(input, { key: 'Enter' })
  expect(onClose).toHaveBeenCalledOnce()
  expect(location.hash).toBe('#/projects')
})

test('Escape closes without choosing', () => {
  const onClose = vi.fn()
  render(<CommandPalette open projects={[]} onClose={onClose} />)
  fireEvent.keyDown(screen.getByRole('combobox', { name: 'Search commands, projects and tasks' }), { key: 'Escape' })
  expect(onClose).toHaveBeenCalledOnce()
  expect(location.hash).toBe('')
})
