import { useState } from 'react'
import { call, TOKEN, useLoad, type Project } from '../api'
import { Field, Panel, Problem, useAction, when } from '../ui'

type Doc = {
  id: string; project_id: string | null; title: string; kind: string; size: number; pages: number | null
  status: 'ready' | 'no_text'; note: string; created_at: string
}
type Hit = { chunk_id: number; document_id: string; title: string; page: number | null; quote: string; text: string; score: number }
type Answer = {
  found: boolean; answer: string; dropped: number; model: string
  sources: { statement: string; chunk_id: number; document_id: string; title: string; page: number | null; quote: string }[]
}

const MAX_MB = 30
const size = (bytes: number) => (bytes < 1e6 ? `${Math.ceil(bytes / 1000)} kB` : `${(bytes / 1e6).toFixed(1)} MB`)

/** `call` only sends JSON, so a file goes out on its own. */
async function upload(file: File, projectId: string) {
  if (file.size > MAX_MB * 1e6) throw new Error(`This file is larger than ${MAX_MB} MB`)
  const body = new FormData()
  body.append('file', file)
  const r = await fetch(`/api/knowledge/documents${projectId && `?project_id=${encodeURIComponent(projectId)}`}`, {
    method: 'POST', body, headers: { Authorization: `Bearer ${localStorage.getItem(TOKEN) ?? ''}` },
  }).catch(() => { throw new Error('The upload was cut off. Check that Dagsmith is running, then try again.') })
  const data = await r.json().catch(() => undefined)
  if (!r.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : `Dagsmith answered with error ${r.status}`)
  return data as Doc
}

function Quote({ title, page, quote }: { title: string; page: number | null; quote: string }) {
  return (
    <figure>
      <blockquote className="whitespace-pre-line break-words border-l-2 border-accent pl-3">“{quote}”</blockquote>
      <figcaption className="mt-1 break-words text-dim">{title}{page && `, page ${page}`}</figcaption>
    </figure>
  )
}

function Upload({ changed }: { changed: () => Promise<unknown> }) {
  const projects = useLoad<Project[]>('/projects')
  const [added, setAdded] = useState<Doc>()
  const [files, setFiles] = useState(0) // a new key empties the file box
  const { busy, error, submit } = useAction()
  const add = submit(async (form) => {
    setAdded(undefined)
    setAdded(await upload(form.file as unknown as File, form.project))
    setFiles((n) => n + 1)
    await changed()
  })
  return (
    <form onSubmit={add} className="space-y-3">
      <Field label="File" hint={`PDF, TXT or Markdown, up to ${MAX_MB} MB. It stays on this computer.`}>
        <input key={files} name="file" type="file" required accept=".pdf,.txt,.md,.markdown" /></Field>
      <Field label="For"><select name="project" defaultValue="">
        <option value="">All projects</option>
        {projects.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
      <Problem>{error ?? projects.error}</Problem>
      <button className="btn-main" disabled={busy}>{busy ? 'Reading the file…' : 'Add to library'}</button>
      {added && <p role="status" className={added.note ? 'text-warn' : 'text-good'}>{added.title} was added. {added.note}</p>}
    </form>
  )
}

function DocRow({ doc, changed }: { doc: Doc; changed: () => Promise<unknown> }) {
  const { busy, error, run } = useAction()
  return (
    <li className="space-y-2 py-3">
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="break-words font-medium">{doc.title}</p>
          <p className="text-dim">{[doc.pages && `${doc.pages} ${doc.pages === 1 ? 'page' : 'pages'}`, size(doc.size), when(doc.created_at)].filter(Boolean).join(', ')}</p>
          {doc.note && <p className="text-warn">{doc.note}</p>}
        </div>
        <button className="btn" disabled={busy} aria-label={`Delete ${doc.title}`}
          onClick={() => confirm(`Delete ${doc.title} from the library? This cannot be undone.`) && run(async () => { await call(`/knowledge/documents/${doc.id}`, 'DELETE'); await changed() })}>Delete</button>
      </div>
      <Problem>{error}</Problem>
    </li>
  )
}

function Search() {
  const [hits, setHits] = useState<Hit[]>()
  const { busy, error, submit } = useAction()
  return (
    <div className="space-y-4">
      <form className="flex gap-2" onSubmit={submit(async (f) => { setHits(undefined); setHits(await call(`/knowledge/search?q=${encodeURIComponent(f.q)}`)) })}>
        <input name="q" type="search" required maxLength={1000} aria-label="Search your documents" placeholder="AO3400A gate voltage" />
        <button className="btn shrink-0" disabled={busy}>{busy ? 'Searching…' : 'Search'}</button>
      </form>
      <Problem>{error}</Problem>
      <div role="status">{hits?.length === 0 && <p className="text-dim">Nothing found. Try fewer or other words.</p>}</div>
      <ul className="space-y-4">{hits?.map((h) => <li key={h.chunk_id}><Quote {...h} /></li>)}</ul>
    </div>
  )
}

function Ask() {
  const [result, setResult] = useState<Answer>()
  const { busy, error, submit } = useAction()
  return (
    <div className="space-y-4">
      <form className="space-y-3" onSubmit={submit(async (f) => { setResult(undefined); setResult(await call('/knowledge/ask', 'POST', { question: f.question })) })}>
        <Field label="Question" hint="The passages that match are sent to the AI model you chose in Settings"><textarea name="question" rows={3} required maxLength={2000} /></Field>
        <button className="btn-main" disabled={busy}>{busy ? 'Reading…' : 'Ask'}</button>
      </form>
      <Problem>{error}</Problem>
      <div role="status" className="space-y-3">
        {result && !result.found && <p className="text-warn">{result.answer}</p>}
        {result?.sources.map((s, i) => <div key={i} className="space-y-2"><p className="break-words font-medium">{s.statement}</p><Quote {...s} /></div>)}
        {result?.found && <p className="text-dim">Written by {result.model}. Dagsmith checked that each quote is in the document, not that the statement is right.</p>}
        {!!result?.dropped && <p className="text-dim">{result.dropped} {result.dropped === 1 ? 'statement was' : 'statements were'} left out: no matching quote.</p>}
      </div>
    </div>
  )
}

export function Knowledge() {
  const docs = useLoad<Doc[]>('/knowledge/documents')
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Knowledge</h1>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Panel title="Search"><Search /></Panel>
        <Panel title="Ask your documents"><Ask /></Panel>
        <Panel title="Add a document"><Upload changed={docs.reload} /></Panel>
        <Panel title="Your documents">
          <Problem>{docs.error}</Problem>
          {docs.data?.length === 0 && <p className="text-dim">No documents yet.</p>}
          <ul className="divide-y divide-line">{docs.data?.map((d) => <DocRow key={d.id} doc={d} changed={docs.reload} />)}</ul>
        </Panel>
      </div>
    </div>
  )
}
