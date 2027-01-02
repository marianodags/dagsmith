import { useState } from 'react'
import { call, TOKEN, useLoad, type Project } from '../api'
import { Badge, Confirm, Empty, Field, Loading, Page, Panel, Problem, useAction, useNotify, when } from '../ui'

type Doc = {
  id: string; project_id: string | null; title: string; kind: string; size: number; pages: number | null
  status: 'ready' | 'no_text'; note: string; created_at: string
}
type Hit = { chunk_id: number; document_id: string; title: string; page: number | null; quote: string; text: string; score: number }
type Answer = {
  found: boolean; answer: string; dropped: number; model: string
  sources: { statement: string; chunk_id: number; document_id: string; title: string; page: number | null; quote: string }[]
}
type ResearchDraft = { chunk_id: number; title: string; quote: string; statement: string }
type ResearchNote = {
  id: string; title: string; url: string; retrieved_on: string; source_kind: string; excerpt: string
  claim: string; confidence: string; verification: string; document_id: string | null
}

const MAX_MB = 30
const KIND: Record<string, string> = { pdf: 'PDF', txt: 'Text', md: 'Markdown' }
const size = (bytes: number) => (bytes < 1e6 ? `${Math.ceil(bytes / 1000)} kB` : `${(bytes / 1e6).toFixed(1)} MB`)

const scope = (projectId: string) => (projectId ? `project_id=${encodeURIComponent(projectId)}` : '')

/** `call` only sends JSON, so a file goes out on its own. */
async function upload(file: File, projectId: string) {
  if (file.size > MAX_MB * 1e6) throw new Error(`This file is larger than ${MAX_MB} MB`)
  const body = new FormData()
  body.append('file', file)
  const r = await fetch(`/api/knowledge/documents${projectId && `?${scope(projectId)}`}`, {
    method: 'POST', body, headers: { Authorization: `Bearer ${localStorage.getItem(TOKEN) ?? ''}` },
  }).catch(() => { throw new Error('The upload was cut off. Check that Dagsmith is running, then try again.') })
  const data = await r.json().catch(() => undefined)
  if (!r.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : `Dagsmith answered with error ${r.status}`)
  return data as Doc
}

function Scope({ label, all, hint, projects }: { label: string; all: string; hint?: string; projects?: Project[] }) {
  return (
    <Field label={label} hint={hint}><select name="project" defaultValue="">
      <option value="">{all}</option>
      {projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
  )
}

export function Quote({ title, page, quote }: { title: string; page: number | null; quote: string }) {
  return (
    <figure className="min-w-0 rounded-md border border-line/70 bg-ink/25 p-3">
      <p className="label">Exact words from the document</p>
      <blockquote className="mt-1 whitespace-pre-line break-words border-l-2 border-accent pl-3">“{quote}”</blockquote>
      <figcaption className="mt-1 break-words text-dim">{title}{page && `, page ${page}`}</figcaption>
    </figure>
  )
}

function Upload({ projects, changed }: { projects?: Project[]; changed: () => Promise<unknown> }) {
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
      <Field label="File" hint={`PDF, TXT or Markdown, up to ${MAX_MB} MB. The file stays on this computer. Passages that fit a task are sent to the AI models you chose in Settings.`}>
        <input key={files} name="file" type="file" required accept=".pdf,.txt,.md,.markdown" /></Field>
      <Scope label="For" all="All projects" projects={projects} />
      <Problem>{error}</Problem>
      <button className="btn-main" disabled={busy}>{busy ? 'Reading the file…' : 'Add to library'}</button>
      {added && <p role="status" className={`break-words ${added.note ? 'text-warn' : 'text-good'}`}>{added.title} was added. {added.note}</p>}
    </form>
  )
}

function Search({ projects }: { projects?: Project[] }) {
  const [hits, setHits] = useState<Hit[]>()
  const { busy, error, submit } = useAction()
  return (
    <div className="space-y-4">
      <form className="space-y-3" onSubmit={submit(async (f) => { setHits(undefined); setHits(await call(`/knowledge/search?q=${encodeURIComponent(f.q)}${f.project && `&${scope(f.project)}`}`)) })}>
        <div className="flex flex-wrap gap-2 sm:flex-nowrap">
          <input name="q" type="search" required maxLength={1000} aria-label="Search your documents" placeholder="AO3400A gate voltage" className="min-w-0 flex-1" />
          <button className="btn shrink-0" disabled={busy}>{busy ? 'Searching…' : 'Search'}</button>
        </div>
        <Scope label="Search in" all="The whole library" hint="A project also includes the documents for all projects" projects={projects} />
      </form>
      <Problem>{error}</Problem>
      <div role="status">{hits && <p className="text-dim">{hits.length ? `${hits.length} ${hits.length === 1 ? 'passage' : 'passages'}, the best match first. No model is used.` : 'Nothing found. Try fewer or other words.'}</p>}</div>
      <ul className="space-y-3">{hits?.map((h) => (
        <li key={h.chunk_id} className="space-y-1"><Quote {...h} />
          <details><summary className="w-fit text-dim hover:text-text">Show the whole passage</summary><p className="mt-1 whitespace-pre-line break-words">{h.text}</p></details></li>
      ))}</ul>
    </div>
  )
}

function Ask({ projects, prepare }: { projects?: Project[]; prepare: (source: ResearchDraft) => void }) {
  const [result, setResult] = useState<Answer>()
  const { busy, error, submit } = useAction()
  return (
    <div className="space-y-4">
      <form className="space-y-3" onSubmit={submit(async (f) => {
        setResult(undefined)
        setResult(await call(`/knowledge/ask${f.project && `?${scope(f.project)}`}`, 'POST', { question: f.question }))
      })}>
        <Field label="Question" hint="The passages that match are sent to the AI model you chose in Settings"><textarea name="question" rows={3} required maxLength={2000} /></Field>
        <Scope label="Answer from" all="The whole library" hint="A project also includes the documents for all projects" projects={projects} />
        <button className="btn-main" disabled={busy}>{busy ? 'Reading…' : 'Ask'}</button>
      </form>
      <Problem>{error}</Problem>
      <div role="status" className="space-y-3">
        {result && !result.found && <p className="text-warn">{result.answer}</p>}
        {result?.sources.map((s, i) => (
          <div key={i} className="space-y-2 rounded-md border border-line p-3">
            <div className="border-l-2 border-teal pl-3"><p className="text-xs font-medium text-teal">What the model concluded</p><p className="break-words">{s.statement}</p></div>
            <Quote {...s} />
            <button type="button" className="btn" onClick={() => prepare(s)}>Prepare research note</button>
          </div>
        ))}
        {result?.found && <p className="break-words text-dim">Written by {result.model}. Dagsmith checked that each quote is in the document, not that the statement is right.</p>}
        {!!result?.dropped && <p className="text-dim">{result.dropped} {result.dropped === 1 ? 'statement was' : 'statements were'} left out: no matching quote.</p>}
      </div>
    </div>
  )
}

function NotesList({ projectId }: { projectId: string }) {
  const { data, error, reload } = useLoad<ResearchNote[]>(`/projects/${projectId}/research-notes`)
  return <div className="space-y-3">
    <Problem retry={reload}>{error}</Problem>
    {!data && !error && <Loading what="Loading research notes" />}
    {data?.length === 0 && <Empty>No research notes for this project yet.</Empty>}
    {data?.map((n) => <article key={n.id} className="space-y-2 rounded-md border border-line bg-ink/20 p-3">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1"><p className="font-medium break-words">{n.title}</p>
        <span className={`text-xs ${n.verification === 'excerpt_matched' ? 'text-good' : 'text-warn'}`}>{n.verification === 'excerpt_matched' ? 'Excerpt matched local document' : 'Source unverified'}</span></div>
      <p className="text-xs text-dim">{n.source_kind} · Retrieved {n.retrieved_on} · {n.confidence} confidence</p>
      {n.url && <a className="break-all text-accent underline" href={n.url} target="_blank" rel="noreferrer">{n.url}</a>}
      <p className="break-words">{n.claim}</p><blockquote className="break-words border-l-2 border-accent pl-3 text-sm">{n.excerpt}</blockquote>
    </article>)}
  </div>
}

function ResearchNotes({ projects, draft, clearDraft }: { projects?: Project[]; draft?: ResearchDraft; clearDraft: () => void }) {
  const [projectId, setProjectId] = useState('')
  const [revision, setRevision] = useState(0)
  const { busy, error, submit } = useAction()
  const save = submit(async (f) => {
    await call(`/projects/${projectId}/research-notes`, 'POST', {
      title: f.title, url: f.url || null, retrieved_on: f.retrieved_on, source_kind: f.source_kind,
      excerpt: f.excerpt, claim: f.claim, confidence: f.confidence, chunk_id: draft?.chunk_id ?? null,
    })
    setRevision((n) => n + 1)
    clearDraft()
  })
  return <div className="space-y-4">
    {draft && <div className="flex flex-wrap items-center gap-3"><p className="text-sm text-dim">Prepared from a local passage.</p><button type="button" className="btn" onClick={clearDraft}>Start a manual note</button></div>}
    <Field label="Research project"><select value={projectId} onChange={(e) => setProjectId(e.target.value)}>
      <option value="">Choose a project</option>{projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
    </select></Field>
    {projectId && <>
      <form key={`${draft?.chunk_id ?? 'manual'}-${revision}`} onSubmit={save} className="space-y-3">
        <Field label="Source title"><input name="title" required maxLength={300} defaultValue={draft?.title ?? ''} /></Field>
        <Field label="Source URL" hint={draft ? 'Optional for a local passage.' : 'Required for sources without a local passage.'}><input name="url" type="url" required={!draft} maxLength={2000} /></Field>
        <Field label="Retrieved on"><input name="retrieved_on" type="date" required defaultValue={new Date().toISOString().slice(0, 10)} /></Field>
        <Field label="Source kind" hint="Classify the source yourself."><select name="source_kind" defaultValue="other">
          <option value="official">Official documentation</option><option value="community">Community</option><option value="research">Research</option><option value="standard">Standard</option><option value="other">Other</option>
        </select></Field>
        <Field label="Excerpt"><textarea name="excerpt" required maxLength={4000} defaultValue={draft?.quote ?? ''} /></Field>
        <Field label="Technical claim"><textarea name="claim" required maxLength={4000} defaultValue={draft?.statement ?? ''} /></Field>
        <Field label="Confidence" hint="Your assessment of the claim."><select name="confidence" defaultValue="low"><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></Field>
        <Problem>{error}</Problem><button className="btn-main" disabled={busy}>Save research note</button>
      </form>
      <NotesList key={`${projectId}-${revision}`} projectId={projectId} />
    </>}
  </div>
}

const SHARED = 'shared'

function Library({ docs, projects, changed }: { docs: Doc[]; projects?: Project[]; changed: () => Promise<unknown> }) {
  const [name, setName] = useState('')
  const [project, setProject] = useState('')
  const [kind, setKind] = useState('')
  const [asked, setAsked] = useState<Doc>()
  const { busy, error, run } = useAction()
  const say = useNotify()
  const owner = (d: Doc) => (d.project_id ? projects?.find((p) => p.id === d.project_id)?.name ?? 'Another project' : 'All projects')
  const shown = docs.filter((d) => d.title.toLowerCase().includes(name.trim().toLowerCase()) && (!kind || d.kind === kind) && (!project || (d.project_id ?? SHARED) === project))
  const remove = (d: Doc) => {
    setAsked(undefined)
    void run(async () => { await call(`/knowledge/documents/${d.id}`, 'DELETE'); say(`${d.title} was deleted`, 'good'); await changed() })
  }
  if (!docs.length) return <Empty>No documents yet. Add a datasheet, a manual or your own notes. Dagsmith can then search them and quote from them.</Empty>
  return (
    <div className="space-y-3">
      <div role="search" aria-label="Filter documents" className="grid gap-3 rounded-md border border-line bg-panel/50 p-3 sm:grid-cols-3">
        <Field label="Name contains"><input type="search" value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Belongs to"><select value={project} onChange={(e) => setProject(e.target.value)}>
          <option value="">Any project</option><option value={SHARED}>Shared by all projects</option>
          {projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
        <Field label="Kind"><select value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="">Any kind</option>{Object.entries(KIND).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></Field>
      </div>
      <Problem>{error}</Problem>
      <p role="status" className="text-xs text-dim">{shown.length} of {docs.length} {docs.length === 1 ? 'document' : 'documents'}</p>
      {shown.length === 0 && <Empty>Nothing matches these document filters.</Empty>}
      {shown.length > 0 && <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Documents">
        <table className="w-full min-w-[46rem] text-left">
          <thead className="label border-b border-line"><tr>
            <th className="py-2 pr-4 font-medium">Name</th><th className="pr-4 font-medium">Project</th><th className="pr-4 font-medium">Kind</th><th className="pr-4 text-right font-medium">Pages</th>
            <th className="pr-4 text-right font-medium">Size</th><th className="pr-4 font-medium">Status</th><th className="pr-4 font-medium">Added</th><th><span className="sr-only">Action</span></th></tr></thead>
          <tbody className="divide-y divide-line/60">{shown.map((d) => (
            <tr key={d.id} className="align-top">
              <td className="max-w-80 py-2 pr-4"><p className="break-words font-medium">{d.title}</p>{d.note && <p className="text-warn">{d.note}</p>}</td>
              <td className="max-w-48 break-words py-2 pr-4">{owner(d)}</td>
              <td className="py-2 pr-4">{KIND[d.kind] ?? d.kind}</td>
              <td className="py-2 pr-4 text-right font-mono text-xs leading-6">{d.pages ?? '–'}</td>
              <td className="py-2 pr-4 text-right font-mono text-xs leading-6 whitespace-nowrap">{size(d.size)}</td>
              <td className="py-2 pr-4">{d.status === 'ready' ? <Badge tone="good">Can be searched</Badge> : <Badge tone="warn" open>No text to search</Badge>}</td>
              <td className="py-2 pr-4 whitespace-nowrap text-dim">{when(d.created_at)}</td>
              <td className="py-1.5 text-right"><button type="button" className="btn-quiet" disabled={busy} aria-label={`Delete ${d.title}`} onClick={() => setAsked(d)}>Delete</button></td>
            </tr>
          ))}</tbody>
        </table>
      </div>}
      {asked && <Confirm title="Delete this document?" yes="Delete document" danger onYes={() => remove(asked)} onNo={() => setAsked(undefined)}>
        {asked.title} leaves the library and can no longer be searched or quoted. Results that already quote it keep their quote. This cannot be undone.</Confirm>}
    </div>
  )
}

export function Knowledge() {
  const docs = useLoad<Doc[]>('/knowledge/documents')
  const projects = useLoad<Project[]>('/projects')
  const [draft, setDraft] = useState<ResearchDraft>()
  return (
    <Page art="knowledge" title="Knowledge" about="Your own documents, kept on this computer. Reusable components and lessons learned have no store of their own yet.">
      <Problem retry={() => void projects.reload()}>{projects.error}</Problem>
      <div className="grid items-start gap-3 lg:grid-cols-2">
        <Panel title="Search documents" action={<span className="text-xs text-dim">Local search · no model</span>}><Search projects={projects.data} /></Panel>
        <Panel title="Ask your documents" action={<span className="text-xs text-dim">Model assisted · quotes checked</span>}><Ask projects={projects.data} prepare={setDraft} /></Panel>
      </div>
      <Panel title="Project research notes" action={<span className="text-xs text-dim">Claim confidence remains your assessment</span>}><ResearchNotes projects={projects.data} draft={draft} clearDraft={() => setDraft(undefined)} /></Panel>
      <div className="grid items-start gap-3 min-[1440px]:grid-cols-[minmax(0,1fr)_20rem]">
        <Panel title="Your documents">
          <Problem retry={() => void docs.reload()}>{docs.error}</Problem>
          {docs.data ? <Library docs={docs.data} projects={projects.data} changed={docs.reload} /> : !docs.error && <Loading what="Loading documents" />}
        </Panel>
        <Panel title="Add a document"><Upload projects={projects.data} changed={docs.reload} /></Panel>
      </div>
    </Page>
  )
}
