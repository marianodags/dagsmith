import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { useState } from 'react'
import type { Artifact } from '../api'
import { Tabs } from '../ui'
import { ArtifactNavigator } from './ArtifactNavigator'

afterEach(cleanup)

test('project artifact search finds historical content and restores navigation', () => {
  const artifacts = [
    { id: 'new', type: 'CircuitDesign', version: 2, author: 'engineer', state: 'proposed', content: { note: 'current' } },
    { id: 'old', type: 'CircuitDesign', version: 1, author: 'engineer', state: 'proposed', content: { note: 'sensor range' } },
  ] as unknown as Artifact[]
  const open = vi.fn()
  render(<ArtifactNavigator project="p1" artifacts={artifacts} retry={vi.fn()} onOpen={open}><p>Current navigation</p></ArtifactNavigator>)
  const search = screen.getByLabelText(/^Search project artifacts/)
  fireEvent.change(search, { target: { value: 'sensor range' } })
  const result = screen.getByRole('link', { name: /Circuit design · v1/ })
  expect(result.getAttribute('href')).toBe('#/workspace/p1/old')
  expect(screen.queryByText('Current navigation')).toBeNull()
  fireEvent.click(result)
  expect(open).toHaveBeenCalledOnce()
  fireEvent.change(search, { target: { value: 'missing' } })
  expect(screen.getByText('Try a different term or clear the search.')).toBeTruthy()
  fireEvent.keyDown(search, { key: 'Escape' })
  expect(screen.getByText('Current navigation')).toBeTruthy()
})

test('tabs support Home and End with focus on the selected tab', () => {
  function Example() {
    const [value, setValue] = useState('one')
    return <Tabs label="Views" value={value} onChange={setValue} tabs={['one', 'two', 'three'].map((id) => ({ id, label: id, content: id }))} />
  }
  render(<Example />)
  fireEvent.keyDown(screen.getByRole('tab', { name: 'one' }), { key: 'End' })
  expect(screen.getByRole('tab', { name: 'three' }).getAttribute('aria-selected')).toBe('true')
  fireEvent.keyDown(screen.getByRole('tab', { name: 'three' }), { key: 'Home' })
  expect(screen.getByRole('tab', { name: 'one' }).getAttribute('aria-selected')).toBe('true')
})
