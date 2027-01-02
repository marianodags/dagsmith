import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { TOKEN, type Project } from '../api'
import { Academic } from './Academic'

const at = '2026-01-01T00:00:00Z'
const project = { id: 'p1', name: 'USB logger', description: 'A logger', status: 'IDEA', disciplines: [], folder: 'C:/x', created_at: at, updated_at: at } as Project
const summary = {
  id: 'paper1', title: 'USB Temperature Logger', paper_type: 'capstone', project_id: 'p1',
  project_name: 'USB logger', author: 'Ana Cruz', citation_style: 'IEEE', chapters: 2, references: 1,
  drafted_chapters: 1, updated_at: at,
}
const paper = {
  id: 'paper1', project_id: 'p1', project_name: 'USB logger', title: 'USB Temperature Logger',
  paper_type: 'capstone', author: 'Ana Cruz', institution: 'State University', department: 'Engineering',
  degree: 'BS Electronics', advisor: 'Prof. Reyes', citation_style: 'IEEE',
  abstract: 'This capstone measures temperature over USB.', keywords: ['temperature', 'USB'],
  research_question: 'Can a low-cost logger measure temperature?', methodology: 'Design and bench test.',
  chapters: [{
    id: 'c1', paper_id: 'paper1', position: 1, title: 'Introduction', purpose: 'Frame the problem.',
    sections: ['Background'], content: '## Background\n\nTemperature logging matters [1].', status: 'drafted',
    model: 'Fake: m', cited_numbers: [1], created_at: at, updated_at: at,
  }],
  references: [{
    id: 'r1', paper_id: 'paper1', number: 1, title: 'TMP117 datasheet', authors: 'Texas Instruments',
    year: '2024', source: 'TI', url: '', kind: 'report', document_id: 'doc1', artifact_id: null,
    page: 2, quote: 'TMP117 accuracy is 0.1 C over the range.', note: '', formatted: 'Texas Instruments, "TMP117 datasheet," TI, 2024.',
    created_at: at,
  }],
  library_documents: [
    { id: 'doc1', title: 'TMP117 datasheet', kind: 'pdf', pages: 40, status: 'ready', linked: true },
    { id: 'doc2', title: 'Application note', kind: 'pdf', pages: 12, status: 'ready', linked: false },
  ],
  evidence: [{ id: 'a1', type: 'TestReport', version: 1, state: 'ready', author: 'qa', created_at: at }],
  created_at: at, updated_at: at,
}

let answers: Record<string, unknown>
let sent: { url: string; method: string; body?: unknown }[]

beforeEach(() => {
  localStorage.clear()
  localStorage.setItem(TOKEN, 'test-token')
  location.hash = ''
  sent = []
  answers = {
    '/api/projects': [project],
    '/api/academic/papers': [summary],
    '/api/academic/papers/paper1': paper,
  }
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    if (method !== 'GET') {
      sent.push({ url, method, body: init?.body ? JSON.parse(init.body as string) : undefined })
      if (method === 'DELETE') return new Response(null, { status: 204 })
      return Response.json(method === 'POST' && url === '/api/academic/papers' ? { ...paper, id: 'new-paper' } : {})
    }
    if (url in answers) return Response.json(answers[url])
    return Response.json({ detail: `Not found ${url}` }, { status: 404 })
  }))
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  location.hash = ''
})

test('the paper list creates a paper with its linked project and settings', async () => {
  render(<Academic />)
  expect(await screen.findByText('USB Temperature Logger')).toBeTruthy()
  expect(screen.getByText('1 of 2 chapters with text')).toBeTruthy()
  expect(screen.getByText('1 reference')).toBeTruthy()

  fireEvent.change(screen.getByLabelText(/^Paper title/), { target: { value: 'New paper' } })
  fireEvent.change(screen.getByLabelText(/^Paper type/), { target: { value: 'thesis' } })
  fireEvent.change(screen.getByLabelText(/^Citation style/), { target: { value: 'APA 7' } })
  fireEvent.change(screen.getByLabelText(/Linked Dagsmith project/), { target: { value: 'p1' } })
  fireEvent.change(screen.getByLabelText(/^Author/), { target: { value: 'Ana Cruz' } })
  fireEvent.click(screen.getByRole('button', { name: 'Create paper' }))
  await vi.waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0]).toMatchObject({
    url: '/api/academic/papers', method: 'POST',
    body: {
      title: 'New paper', paper_type: 'thesis', project_id: 'p1', author: 'Ana Cruz',
      citation_style: 'APA 7', research_question: '', methodology: '',
    },
  })
})

test('paper details, chapters and references load under their tabs', async () => {
  render(<Academic id="paper1" />)
  expect(await screen.findByRole('heading', { name: 'USB Temperature Logger' })).toBeTruthy()
  expect(screen.getByText('TMP117 datasheet')).toBeTruthy()
  expect(screen.getByText(/Test report/)).toBeTruthy()
  expect(screen.getByText('Used as reference')).toBeTruthy()

  fireEvent.click(screen.getByRole('tab', { name: /Chapters/ }))
  expect(await screen.findByText(/Temperature logging matters/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Redraft chapter' }))
  await vi.waitFor(() => expect(sent.find((c) => c.url === '/api/academic/chapters/c1/draft')).toEqual({
    url: '/api/academic/chapters/c1/draft', method: 'POST', body: { instructions: '', replace: true },
  }))

  fireEvent.click(screen.getByRole('tab', { name: /References/ }))
  expect(await screen.findByText(/Texas Instruments, "TMP117 datasheet/)).toBeTruthy()
  expect(screen.getByText(/page 2/)).toBeTruthy()
  fireEvent.click(screen.getByRole('tab', { name: /Preview and export/ }))
  expect(screen.getByRole('button', { name: 'Download DOCX' })).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Download HTML' })).toBeTruthy()
})

test('a library reference sends the exact quote and page, and delete asks first', async () => {
  render(<Academic id="paper1" />)
  fireEvent.click(await screen.findByRole('tab', { name: /References/ }))
  const form = screen.getByRole('heading', { name: 'Add from the document library' }).closest('section')!
  fireEvent.change(within(form).getByLabelText(/Library document/), { target: { value: 'doc2' } })
  fireEvent.change(within(form).getByLabelText(/^Page/), { target: { value: '12' } })
  fireEvent.change(within(form).getByLabelText(/^Exact quote/), { target: { value: 'A quoted line from a datasheet.' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Add library reference' }))
  await vi.waitFor(() => expect(sent.find((c) => c.url === '/api/academic/papers/paper1/references')).toMatchObject({
    url: '/api/academic/papers/paper1/references', method: 'POST',
    body: { document_id: 'doc2', page: 12, quote: 'A quoted line from a datasheet.' },
  }))
  await vi.waitFor(() => expect(within(form).getByRole('button', { name: 'Add library reference' })).toBeTruthy())

  fireEvent.click(screen.getByRole('button', { name: 'Delete reference 1' }))
  expect(sent.some((c) => c.method === 'DELETE')).toBe(false)
  screen.getByText('Delete reference 1?')
  fireEvent.click(screen.getByText('Delete reference'))
  await vi.waitFor(() => expect(sent.find((c) => c.method === 'DELETE')).toMatchObject({
    url: '/api/academic/references/r1', method: 'DELETE',
  }))
})

test('a missing paper shows its error and can be reloaded', async () => {
  delete answers['/api/academic/papers/paper1']
  render(<Academic id="paper1" />)
  expect(await screen.findByText('Not found /api/academic/papers/paper1')).toBeTruthy()
  const before = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.filter(([url]) => String(url).endsWith('/paper1')).length
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await vi.waitFor(() => expect((fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.filter(([url]) => String(url).endsWith('/paper1')).length).toBeGreaterThan(before))
})
