import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { Project } from '../api'
import { Portfolio } from './Portfolio'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

test('portfolio preview switches to the study guide for the selected project', async () => {
  const fetchMock = vi.fn(async () => Response.json({ project_name: 'Study', notice: 'No new tests were performed.',
    sections: [{ title: 'Technical specification', lines: ['REQ-1'], source: 'Requirements' }],
    study: [{ topic: 'Architecture', explanation: 'Recorded decision', source: 'ADR-1' }] }))
  vi.stubGlobal('fetch', fetchMock)
  render(<Portfolio projects={[{ id: 'p1', name: 'Study' } as Project]} />)
  fireEvent.change(screen.getByLabelText('Portfolio project'), { target: { value: 'p1' } })
  expect(await screen.findByText('Technical specification')).toBeTruthy()
  expect(fetchMock.mock.calls[0]).toEqual(['/api/projects/p1/portfolio', expect.anything()])
  fireEvent.click(screen.getByText('Study mode'))
  expect(screen.getByText('Recorded decision')).toBeTruthy()
  fireEvent.click(screen.getByText('Hide study mode'))
  expect(screen.getByText('Technical specification')).toBeTruthy()
})
