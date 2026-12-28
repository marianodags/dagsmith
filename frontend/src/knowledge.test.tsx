import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Knowledge } from './pages/Knowledge'

const doc = { id: 'd1', project_id: null, title: 'scan.pdf', kind: 'pdf', size: 2000, pages: 1, status: 'no_text', note: 'No text found. It may be a scan.', created_at: '2026-01-01T00:00:00Z' }
const source = { statement: 'It uses 500 mA.', chunk_id: 1, document_id: 'd1', title: 'pump.pdf', page: 4, quote: 'uses 500 mA' }

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

test('lists, asks, uploads and deletes only after a yes', async () => {
  const sent: [string, RequestInit][] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    sent.push([url, init])
    if (init.method === 'DELETE') return new Response(null, { status: 204 })
    if (url.endsWith('/ask')) return Response.json({ found: true, answer: '', dropped: 1, model: 'Fake: m', sources: [source] })
    if (init.method === 'POST') return Response.json({ detail: 'This file is empty' }, { status: 422 })
    return Response.json(url.endsWith('/documents') ? [doc] : [])
  }))
  render(<Knowledge />)
  await screen.findByText('No text found. It may be a scan.')

  fireEvent.change(screen.getByLabelText(/^Question/), { target: { value: 'How much current?' } })
  fireEvent.click(screen.getByText('Ask'))
  await screen.findByText('pump.pdf, page 4')
  screen.getByText('1 statement was left out: no matching quote.')

  fireEvent.change(screen.getByLabelText(/^File/), { target: { files: [new File([''], 'a.txt')] } })
  fireEvent.submit(screen.getByText('Add to library').closest('form')!)
  await screen.findByText('This file is empty')
  expect(sent.at(-1)![1].body).toBeInstanceOf(FormData)

  const answer = vi.fn(() => false)
  vi.stubGlobal('confirm', answer)
  fireEvent.click(screen.getByLabelText('Delete scan.pdf'))
  expect(sent.some(([, i]) => i.method === 'DELETE')).toBe(false)
  answer.mockReturnValue(true)
  fireEvent.click(screen.getByLabelText('Delete scan.pdf'))
  await waitFor(() => expect(sent.some(([u, i]) => u === '/api/knowledge/documents/d1' && i.method === 'DELETE')).toBe(true))
})
