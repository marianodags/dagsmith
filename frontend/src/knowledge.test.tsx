import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Knowledge } from './pages/Knowledge'

const doc = { id: 'd1', project_id: null, title: 'scan.pdf', kind: 'pdf', size: 2000, pages: 1, status: 'no_text', note: 'No text found. It may be a scan.', created_at: '2026-01-01T00:00:00Z' }
const source = { statement: 'It uses 500 mA.', chunk_id: 1, document_id: 'd1', title: 'pump.pdf', page: 4, quote: 'uses 500 mA' }

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

test('prepares a local quote as a project research note', async () => {
  const sent: [string, RequestInit][] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    sent.push([url, init])
    if (url.endsWith('/ask')) return Response.json({ found: true, answer: '', dropped: 0, model: 'test', sources: [source] })
    if (init.method === 'POST') return Response.json({ id: 'n1' }, { status: 201 })
    return Response.json(url === '/api/projects' ? [{ id: 'p1', name: 'Waterer' }] : [])
  }))
  render(<Knowledge />)
  fireEvent.change(screen.getByLabelText(/^Question/), { target: { value: 'Current?' } })
  fireEvent.click(screen.getByText('Ask'))
  fireEvent.click(await screen.findByText('Prepare research note'))
  fireEvent.change(screen.getByLabelText('Research project'), { target: { value: 'p1' } })
  expect((screen.getByLabelText('Source title') as HTMLInputElement).value).toBe('pump.pdf')
  fireEvent.click(screen.getByText('Save research note'))
  await waitFor(() => expect(sent.some(([url, init]) => url === '/api/projects/p1/research-notes' && init.method === 'POST')).toBe(true))
  const body = JSON.parse(sent.find(([url, init]) => url === '/api/projects/p1/research-notes' && init.method === 'POST')![1].body as string)
  expect(body).toMatchObject({ chunk_id: 1, excerpt: 'uses 500 mA', claim: 'It uses 500 mA.', confidence: 'low' })
})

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
  screen.getByText('What the model concluded')
  screen.getByText('Exact words from the document')
  screen.getByText('1 statement was left out: no matching quote.')

  fireEvent.change(screen.getByLabelText(/^File/), { target: { files: [new File([''], 'a.txt')] } })
  fireEvent.submit(screen.getByText('Add to library').closest('form')!)
  await screen.findByText('This file is empty')
  expect(sent.at(-1)![1].body).toBeInstanceOf(FormData)

  fireEvent.click(screen.getByLabelText('Delete scan.pdf'))
  fireEvent.click(screen.getByText('Cancel'))
  expect(sent.some(([, i]) => i.method === 'DELETE')).toBe(false)
  fireEvent.click(screen.getByLabelText('Delete scan.pdf'))
  fireEvent.click(screen.getByText('Delete document'))
  await waitFor(() => expect(sent.some(([u, i]) => u === '/api/knowledge/documents/d1' && i.method === 'DELETE')).toBe(true))
})

test('filters the list, and searches only in the chosen project', async () => {
  const urls: string[] = []
  const hit = { chunk_id: 3, document_id: 'd2', title: 'pump.md', page: null, quote: 'uses 500 mA', text: 'The pump uses 500 mA at 5 V.', score: 1 }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    urls.push(url)
    return Response.json(url.endsWith('/documents') ? [doc, { ...doc, id: 'd2', project_id: 'p1', title: 'pump.md', kind: 'md', pages: null, status: 'ready', note: '' }]
      : url.includes('/search') ? [hit] : [{ id: 'p1', name: 'Waterer' }])
  }))
  render(<Knowledge />)
  await screen.findByText('2 of 2 documents')
  fireEvent.change(screen.getByLabelText('Belongs to'), { target: { value: 'shared' } })
  expect(screen.queryByText('pump.md')).toBeNull()
  fireEvent.change(screen.getByLabelText('Belongs to'), { target: { value: 'p1' } })
  fireEvent.change(screen.getByLabelText('Kind'), { target: { value: 'md' } })
  screen.getByText('1 of 2 documents')
  screen.getByText('Can be searched')

  fireEvent.change(screen.getByLabelText('Search your documents'), { target: { value: 'pump' } })
  fireEvent.change(screen.getByLabelText(/^Search in/), { target: { value: 'p1' } })
  fireEvent.click(screen.getByRole('button', { name: 'Search' }))
  await screen.findByText('“uses 500 mA”')
  expect(urls.at(-1)).toBe('/api/knowledge/search?q=pump&project_id=p1')
})
