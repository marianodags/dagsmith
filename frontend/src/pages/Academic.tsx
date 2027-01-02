import { useState, type FormEvent } from 'react'
import { Portfolio } from '../components/Portfolio'
import { call, downloadFile, useLoad, type Project } from '../api'
import { Badge, Confirm, Empty, Field, Loading, Page, Panel, Problem, Tabs, useAction, useNotify, when, words, type Tone } from '../ui'

type PaperSummary = {
  id: string; title: string; paper_type: string; project_id: string | null; project_name: string | null
  author: string; citation_style: string; chapters: number; references: number; drafted_chapters: number; updated_at: string
}
type Chapter = {
  id: string; paper_id: string; position: number; title: string; purpose: string; sections: string[]
  content: string; status: string; model: string; cited_numbers: number[]; created_at: string; updated_at: string
}
type Reference = {
  id: string; paper_id: string; number: number; title: string; authors: string; year: string; source: string
  url: string; kind: string; document_id: string | null; artifact_id: string | null; page: number | null
  quote: string; note: string; formatted: string; created_at: string
}
type LibraryDoc = { id: string; title: string; kind: string; pages: number | null; status: string; linked: boolean }
type Evidence = { id: string; type: string; version: number; state: string; author: string; created_at: string }
type Paper = {
  id: string; project_id: string | null; project_name: string | null; title: string; paper_type: string
  author: string; institution: string; department: string; degree: string; advisor: string; citation_style: string
  abstract: string; keywords: string[]; research_question: string; methodology: string
  chapters: Chapter[]; references: Reference[]; library_documents: LibraryDoc[]; evidence: Evidence[]
  created_at: string; updated_at: string
}

const TYPES: [string, string][] = [['capstone', 'Capstone project'], ['thesis', 'Thesis'], ['research_paper', 'Research paper']]
const STYLES = ['APA 7', 'MLA 9', 'IEEE', 'Chicago', 'Harvard']
const KINDS = ['journal', 'book', 'chapter', 'web', 'report', 'thesis', 'standard', 'project', 'other']
const typeName = (value: string) => TYPES.find(([id]) => id === value)?.[1] ?? words(value)
const text = (form: FormData, key: string) => String(form.get(key) ?? '').trim()
const list = (value: string) => value.split(',').map((x) => x.trim()).filter(Boolean)
const safeName = (title: string) =>
  title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60) || 'paper'

const statusTone = (status: string): Tone => (status === 'drafted' ? 'good' : status === 'edited' ? 'accent' : 'dim')

function CreatePaper({ projects, changed }: { projects?: Project[]; changed: () => Promise<unknown> }) {
  const { busy, error, run } = useAction()
  return (
    <form className="space-y-3" onSubmit={(e) => {
      e.preventDefault()
      const form = new FormData(e.currentTarget)
      void run(async () => {
        const made = await call<Paper>('/academic/papers', 'POST', {
          title: text(form, 'title'), paper_type: text(form, 'paper_type') || 'capstone',
          project_id: text(form, 'project_id') || null, author: text(form, 'author'),
          institution: text(form, 'institution'), department: text(form, 'department'),
          degree: text(form, 'degree'), advisor: text(form, 'advisor'),
          citation_style: text(form, 'citation_style') || 'APA 7',
          research_question: text(form, 'research_question'), methodology: text(form, 'methodology'),
        })
        await changed()
        location.hash = `#/academic/${made.id}`
      })
    }}>
      <Field label="Paper title" hint="Required. The model writes in this paper's language.">
        <input name="title" required maxLength={300} placeholder="Design of a USB temperature logger" />
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Paper type">
          <select name="paper_type" defaultValue="capstone">{TYPES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select>
        </Field>
        <Field label="Citation style">
          <select name="citation_style" defaultValue="APA 7">{STYLES.map((s) => <option key={s}>{s}</option>)}</select>
        </Field>
      </div>
      <Field label="Linked Dagsmith project" hint="Artifacts and project documents become writing evidence and library search stays inside this project.">
        <select name="project_id" defaultValue="">
          <option value="">No project yet</option>
          {projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Author"><input name="author" maxLength={200} /></Field>
        <Field label="Advisor"><input name="advisor" maxLength={200} /></Field>
        <Field label="Institution"><input name="institution" maxLength={200} /></Field>
        <Field label="Department"><input name="department" maxLength={200} /></Field>
        <Field label="Degree"><input name="degree" maxLength={160} placeholder="BS Electronics Engineering" /></Field>
      </div>
      <Field label="Research question"><textarea name="research_question" rows={2} maxLength={2000} /></Field>
      <Field label="Methodology"><textarea name="methodology" rows={2} maxLength={2000} /></Field>
      <Problem>{error}</Problem>
      <button className="btn-main" disabled={busy}>{busy ? 'Creating…' : 'Create paper'}</button>
    </form>
  )
}

function PaperList({ papers, projects }: { papers: ReturnType<typeof useLoad<PaperSummary[]>>; projects: ReturnType<typeof useLoad<Project[]>> }) {
  return (
    <Page art="academic" title="Academic" about="Capstone, thesis and research papers built from your Dagsmith projects, artifacts and document library. You review every draft and every citation.">
      <Problem retry={() => { void papers.reload(); void projects.reload() }}>{papers.error ?? projects.error}</Problem>
      <Portfolio projects={projects.data} />
      <div className="grid items-start gap-3 lg:grid-cols-[minmax(0,1fr)_24rem]">
        <Panel title="Your papers" action={papers.data && <span className="font-mono text-xs text-dim">{papers.data.length} {papers.data.length === 1 ? 'paper' : 'papers'}</span>}>
          {!papers.data && !papers.error && <Loading what="Loading papers" />}
          {papers.data?.length === 0 && <Empty>No paper yet. Create one and link it to a Dagsmith project to build chapters from the project's evidence.</Empty>}
          {papers.data && papers.data.length > 0 && (
            <ul className="divide-y divide-line/60">
              {papers.data.map((p) => (
                <li key={p.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
                  <div className="min-w-0 space-y-1">
                    <a href={`#/academic/${p.id}`} className="font-medium text-text hover:text-accent hover:underline">{p.title}</a>
                    <p className="text-sm text-dim">{typeName(p.paper_type)} · {p.citation_style}{p.author && ` · ${p.author}`}{p.project_name && ` · ${p.project_name}`}</p>
                    <div className="flex flex-wrap items-center gap-3 text-xs text-dim">
                      <Badge tone={p.drafted_chapters === p.chapters && p.chapters > 0 ? 'good' : 'warn'} open={p.drafted_chapters < p.chapters}>
                        {p.drafted_chapters} of {p.chapters} chapters with text
                      </Badge>
                      <span>{p.references} {p.references === 1 ? 'reference' : 'references'}</span>
                      <span>Updated {when(p.updated_at)}</span>
                    </div>
                  </div>
                  <a className="btn min-h-9 shrink-0" href={`#/academic/${p.id}`}>Open paper</a>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title="Start a paper" action={<span className="text-xs text-dim">Review every draft and citation</span>}><CreatePaper projects={projects.data} changed={papers.reload} /></Panel>
      </div>
    </Page>
  )
}

function Overview({ paper, projects, changed }: { paper: Paper; projects?: Project[]; changed: () => Promise<unknown> }) {
  const { busy, error, run } = useAction()
  const say = useNotify()
  const [replaceAll, setReplaceAll] = useState(false)
  return (
    <div className="space-y-4">
      <Panel title="Paper details">
        <form key={paper.updated_at} className="space-y-3" onSubmit={(e) => {
          e.preventDefault()
          const form = new FormData(e.currentTarget)
          void run(async () => {
            await call(`/academic/papers/${paper.id}`, 'PATCH', {
              title: text(form, 'title'), paper_type: text(form, 'paper_type'),
              project_id: text(form, 'project_id') || null, author: text(form, 'author'),
              institution: text(form, 'institution'), department: text(form, 'department'),
              degree: text(form, 'degree'), advisor: text(form, 'advisor'),
              citation_style: text(form, 'citation_style'), abstract: text(form, 'abstract'),
              keywords: list(text(form, 'keywords')), research_question: text(form, 'research_question'),
              methodology: text(form, 'methodology'),
            })
            say('Paper details saved', 'good')
            await changed()
          })
        }}>
          <Field label="Paper title"><input name="title" required maxLength={300} defaultValue={paper.title} /></Field>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Field label="Paper type"><select name="paper_type" defaultValue={paper.paper_type}>
              {TYPES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></Field>
            <Field label="Citation style"><select name="citation_style" defaultValue={paper.citation_style}>
              {STYLES.map((s) => <option key={s}>{s}</option>)}</select></Field>
            <Field label="Linked project"><select name="project_id" defaultValue={paper.project_id ?? ''}>
              <option value="">No project</option>
              {projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              {paper.project_id && !projects?.some((p) => p.id === paper.project_id) && <option value={paper.project_id}>{paper.project_name ?? paper.project_id}</option>}
            </select></Field>
            <Field label="Author"><input name="author" maxLength={200} defaultValue={paper.author} /></Field>
            <Field label="Advisor"><input name="advisor" maxLength={200} defaultValue={paper.advisor} /></Field>
            <Field label="Institution"><input name="institution" maxLength={200} defaultValue={paper.institution} /></Field>
            <Field label="Department"><input name="department" maxLength={200} defaultValue={paper.department} /></Field>
            <Field label="Degree"><input name="degree" maxLength={160} defaultValue={paper.degree} /></Field>
          </div>
          <Field label="Keywords" hint="Separate with commas. Up to 12.">
            <input name="keywords" defaultValue={paper.keywords.join(', ')} />
          </Field>
          <Field label="Abstract" hint="Generated with the outline when this is empty, or write your own here.">
            <textarea name="abstract" rows={5} maxLength={4000} defaultValue={paper.abstract} />
          </Field>
          <Field label="Research question"><textarea name="research_question" rows={2} maxLength={2000} defaultValue={paper.research_question} /></Field>
          <Field label="Methodology"><textarea name="methodology" rows={2} maxLength={2000} defaultValue={paper.methodology} /></Field>
          <Problem>{error}</Problem>
          <div className="flex flex-wrap items-center gap-3">
            <button className="btn-main" disabled={busy}>{busy ? 'Saving…' : 'Save details'}</button>
            {paper.project_id && !replaceAll && <button type="button" className="btn" onClick={() => setReplaceAll(true)}>Detach project</button>}
            {replaceAll && <span className="text-warn">Saving with “No project” detaches the project. Existing references stay.</span>}
          </div>
        </form>
      </Panel>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Panel title="Project evidence">
          {!paper.project_id && <p className="text-dim">This paper is not linked to a project yet. Choose one above to bring its latest artifacts into drafts. You can still use the document library.</p>}
          {paper.project_id && paper.evidence.length === 0 && <p className="text-dim">The linked project has no artifacts yet. Drafts will only use your paper text, references and library passages.</p>}
          {paper.evidence.length > 0 && (
            <>
              <p className="text-dim">Latest artifact of each type is shown to the model as untrusted evidence, not as instructions.</p>
              <ul className="mt-2 divide-y divide-line/60">
                {paper.evidence.map((e) => (
                  <li key={e.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <div><p className="font-medium">{words(e.type.replace(/([a-z])([A-Z])/g, '$1 $2'))}</p>
                      <p className="text-dim">Version {e.version} · {e.state} · by {e.author}</p></div>
                    <span className="text-xs text-dim">{when(e.created_at)}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </Panel>
        <Panel title="Document library">
          {paper.library_documents.length === 0 && <p className="text-dim">No documents in scope. Add PDFs, text or Markdown in Knowledge.</p>}
          {paper.library_documents.length > 0 && (
            <>
              <p className="text-dim">Passages from these documents are searched while drafting. Use exact quotes as references in the References tab.</p>
              <ul className="mt-2 divide-y divide-line/60">
                {paper.library_documents.map((d) => (
                  <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <div className="min-w-0"><p className="truncate font-medium">{d.title}</p>
                      <p className="text-dim">{d.kind.toUpperCase()}{d.pages ? ` · ${d.pages} pages` : ''}</p></div>
                    {d.linked && <Badge tone="good">Used as reference</Badge>}
                  </li>
                ))}
              </ul>
            </>
          )}
        </Panel>
      </div>
    </div>
  )
}

function ChapterEditor({ chapter, changed }: { chapter: Chapter; changed: () => Promise<unknown> }) {
  const { busy, error, run } = useAction()
  const [drafting, setDrafting] = useState(false)
  const [draftError, setDraftError] = useState<string>()
  const [instructions, setInstructions] = useState('')
  const [asking, setAsking] = useState(false)
  const [notify, setNotify] = useState<string>()
  const say = useNotify()
  const [moveError, setMoveError] = useState<string>()
  const [moving, setMoving] = useState(false)
  const hasText = chapter.content.trim().length > 0

  const save = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    void run(async () => {
      await call(`/academic/chapters/${chapter.id}`, 'PATCH', {
        title: text(form, 'title'), purpose: text(form, 'purpose'),
        sections: list(text(form, 'sections')), content: String(form.get('content') ?? ''),
      })
      say(`${chapter.title} saved`, 'good')
      await changed()
    })
  }
  const draft = async () => {
    setDrafting(true)
    setDraftError(undefined)
    try {
      await call(`/academic/chapters/${chapter.id}/draft`, 'POST', { instructions, replace: hasText })
      say(hasText ? 'Chapter redrafted' : 'Chapter drafted', 'good')
      setNotify('The chapter text was updated by the model.')
      await changed()
    } catch (e) {
      setDraftError((e as Error).message)
    } finally {
      setDrafting(false)
    }
  }
  const move = async (direction: 'up' | 'down') => {
    setMoving(true)
    setMoveError(undefined)
    try {
      await call(`/academic/chapters/${chapter.id}/move`, 'POST', { direction })
      await changed()
    } catch (e) {
      setMoveError((e as Error).message)
    } finally {
      setMoving(false)
    }
  }
  const remove = async () => {
    setAsking(false)
    await run(async () => { await call(`/academic/chapters/${chapter.id}`, 'DELETE'); say(`${chapter.title} deleted`, 'good'); await changed() })
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="label">Chapter {chapter.position}</p>
          <h3 className="break-words text-lg font-semibold">{chapter.title}</h3>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-dim">
            <Badge tone={statusTone(chapter.status)} open={chapter.status === 'planned'}>{words(chapter.status)}</Badge>
            {chapter.model && <span>Last draft: {chapter.model}</span>}
            {chapter.cited_numbers.length > 0 && <span>Cited: {chapter.cited_numbers.map((n) => `[${n}]`).join(' ')}</span>}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" disabled={moving} onClick={() => void move('up')}>Move up</button>
          <button type="button" className="btn" disabled={moving} onClick={() => void move('down')}>Move down</button>
          <button type="button" className="btn border-bad/50 text-bad" disabled={busy} onClick={() => setAsking(true)}>Delete chapter</button>
        </div>
      </div>
      <Problem>{moveError}</Problem>

      <div className="rounded-md border border-accent/30 bg-accent/5 p-3">
        <p className="font-medium">Draft with AI</p>
        <p className="text-dim">Uses the <span className="font-mono text-xs">academic_writer</span> model role, or the default model when that role is not set. Pick a model in <a className="link" href="#/settings">Settings</a>. Citation markers are added only from this paper's references.</p>
        <div className="mt-2 space-y-2">
          <Field label="Instructions for this chapter (optional)">
            <textarea rows={2} maxLength={2000} value={instructions} onChange={(e) => setInstructions(e.target.value)} placeholder="Focus on the bench measurements. Keep to 600 words." />
          </Field>
          {hasText && <p className="text-warn">Drafting again replaces the text currently in this chapter. Copy anything you want to keep first.</p>}
          <Problem>{draftError}</Problem>
          <button type="button" className="btn-main" disabled={drafting} onClick={() => void draft()}>
            {drafting ? 'Writing…' : hasText ? 'Redraft chapter' : 'Draft chapter'}
          </button>
          {notify && <p role="status" className="text-xs text-dim">{notify}</p>}
        </div>
      </div>

      <form key={`${chapter.id}-${chapter.updated_at}`} className="space-y-3" onSubmit={save}>
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="Chapter title"><input name="title" required maxLength={300} defaultValue={chapter.title} /></Field>
          <Field label="Section headings" hint="Separate with commas.">
            <input name="sections" defaultValue={chapter.sections.join(', ')} />
          </Field>
        </div>
        <Field label="Purpose"><textarea name="purpose" rows={2} maxLength={2000} defaultValue={chapter.purpose} /></Field>
        <Field label="Chapter text" hint="Markdown headings, paragraphs and lists are kept in every export.">
          <textarea name="content" rows={18} maxLength={200000} defaultValue={chapter.content} className="font-mono text-xs leading-5" />
        </Field>
        <Problem>{error}</Problem>
        <button className="btn-main" disabled={busy}>{busy ? 'Saving…' : 'Save chapter'}</button>
      </form>
      {asking && <Confirm title="Delete this chapter?" yes="Delete chapter" danger onYes={() => void remove()} onNo={() => setAsking(false)}>
        “{chapter.title}” and its text leave the paper. Later chapters move up one number. This cannot be undone.</Confirm>}
    </div>
  )
}

function Chapters({ paper, changed }: { paper: Paper; changed: () => Promise<unknown> }) {
  const [selected, setSelected] = useState<string>()
  const [outlineInstructions, setOutlineInstructions] = useState('')
  const [replace, setReplace] = useState(false)
  const { busy, error, run } = useAction()
  const say = useNotify()
  const [addError, setAddError] = useState<string>()
  const [adding, setAdding] = useState(false)
  const active = paper.chapters.find((c) => c.id === selected) ?? paper.chapters[0]
  const hasDrafted = paper.chapters.some((c) => c.content.trim())

  const generate = () => run(async () => {
    await call(`/academic/papers/${paper.id}/outline`, 'POST', { instructions: outlineInstructions, replace })
    say('Outline generated', 'good')
    setSelected(undefined)
    await changed()
  })
  const add = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    setAdding(true)
    setAddError(undefined)
    void (async () => {
      try {
        const chapter = await call<Chapter>(`/academic/papers/${paper.id}/chapters`, 'POST', {
          title: text(form, 'title'), purpose: text(form, 'purpose'), sections: list(text(form, 'sections')),
        })
        setSelected(chapter.id)
        say('Chapter added', 'good')
        await changed()
      } catch (e) {
        setAddError((e as Error).message)
      } finally {
        setAdding(false)
      }
    })()
  }

  return (
    <div className="space-y-4">
      <Panel title="Build the outline">
        <div className="space-y-3">
          <p className="text-dim">The model proposes chapters and sections from the paper details, linked project evidence, references and library passages. An outline replaces the chapter list; existing drafted text is lost only when you tick the box.</p>
          <Field label="Outline instructions (optional)">
            <textarea rows={2} maxLength={2000} value={outlineInstructions} onChange={(e) => setOutlineInstructions(e.target.value)} placeholder="Use five chapters. Put the bench tests in chapter 4." />
          </Field>
          {hasDrafted && <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} />
            Replace chapters and drafted text
          </label>}
          <Problem>{error}</Problem>
          <button type="button" className="btn-main" disabled={busy} onClick={() => void generate()}>
            {busy ? 'Writing outline…' : paper.chapters.length ? 'Generate a new outline' : 'Generate outline'}
          </button>
        </div>
      </Panel>

      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)]">
        <div className="space-y-4">
          <Panel title={`Chapters${paper.chapters.length ? ` (${paper.chapters.length})` : ''}`}>
            {paper.chapters.length === 0 && <Empty>No chapters yet. Generate an outline, or add a chapter by hand below.</Empty>}
            {paper.chapters.length > 0 && (
              <ol className="space-y-1">
                {paper.chapters.map((c) => (
                  <li key={c.id}>
                    <button type="button" onClick={() => setSelected(c.id)} aria-current={active?.id === c.id ? 'true' : undefined}
                      className={`w-full rounded-md px-2 py-2 text-left transition-colors ${active?.id === c.id ? 'bg-raised text-text' : 'text-dim hover:bg-raised/60 hover:text-text'}`}>
                      <span className="block text-xs text-dim">Chapter {c.position}</span>
                      <span className="block font-medium">{c.title}</span>
                      <span className="mt-1 flex flex-wrap items-center gap-2 text-xs">
                        <Badge tone={statusTone(c.status)} open={c.status === 'planned'}>{words(c.status)}</Badge>
                        {c.content.trim() && <span className="text-dim">{c.content.trim().split(/\s+/).length} words</span>}
                      </span>
                    </button>
                  </li>
                ))}
              </ol>
            )}
          </Panel>
          <Panel title="Add a chapter by hand">
            <form className="space-y-3" onSubmit={add}>
              <Field label="Chapter title"><input name="title" required maxLength={300} /></Field>
              <Field label="Purpose"><textarea name="purpose" rows={2} maxLength={2000} /></Field>
              <Field label="Section headings" hint="Separate with commas."><input name="sections" /></Field>
              <Problem>{addError}</Problem>
              <button className="btn" disabled={adding}>{adding ? 'Adding…' : 'Add chapter'}</button>
            </form>
          </Panel>
        </div>
        <Panel title={active ? `Chapter ${active.position}: ${active.title}` : 'Chapter editor'}>
          {active
            ? <ChapterEditor key={`${active.id}-${active.updated_at}`} chapter={active} changed={changed} />
            : <p className="text-dim">Choose a chapter on the left, or generate an outline to start.</p>}
        </Panel>
      </div>
    </div>
  )
}

function LibraryReferenceForm({ paper, docs, changed }: { paper: Paper; docs: LibraryDoc[]; changed: () => Promise<unknown> }) {
  const { busy, error, run } = useAction()
  const say = useNotify()
  const [version, setVersion] = useState(0)
  if (!docs.length) return <p className="text-dim">Add a document in Knowledge to cite it here.</p>
  return (
    <form key={version} className="space-y-3" onSubmit={(e) => {
      e.preventDefault()
      const form = new FormData(e.currentTarget)
      const page = text(form, 'page')
      void run(async () => {
        await call(`/academic/papers/${paper.id}/references`, 'POST', {
          document_id: text(form, 'document_id'), page: page ? Number(page) : null,
          quote: text(form, 'quote'), authors: text(form, 'authors'), year: text(form, 'year'),
        })
        say('Reference added from the library', 'good')
        setVersion((v) => v + 1)
        await changed()
      })
    }}>
      <Field label="Library document">
        <select name="document_id" required defaultValue="">
          <option value="" disabled>Choose a document</option>
          {docs.map((d) => <option key={d.id} value={d.id} disabled={d.linked}>{d.title}{d.linked ? ' (already a reference)' : ''}</option>)}
        </select>
      </Field>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Page" hint="Leave empty for text files."><input name="page" type="number" min={0} max={100000} /></Field>
        <Field label="Authors"><input name="authors" maxLength={400} placeholder="Texas Instruments" /></Field>
        <Field label="Year"><input name="year" maxLength={20} placeholder="2024" /></Field>
      </div>
      <Field label="Exact quote" hint="Optional, but checked word-for-word in the document on that page. The quote supports the paragraph; the model must not invent claims around it.">
        <textarea name="quote" rows={3} maxLength={4000} />
      </Field>
      <Problem>{error}</Problem>
      <button className="btn-main" disabled={busy}>{busy ? 'Adding…' : 'Add library reference'}</button>
    </form>
  )
}

function ManualReferenceForm({ paper, changed }: { paper: Paper; changed: () => Promise<unknown> }) {
  const { busy, error, run } = useAction()
  const say = useNotify()
  const [version, setVersion] = useState(0)
  return (
    <form key={version} className="space-y-3" onSubmit={(e) => {
      e.preventDefault()
      const form = new FormData(e.currentTarget)
      void run(async () => {
        await call(`/academic/papers/${paper.id}/references`, 'POST', {
          title: text(form, 'title'), authors: text(form, 'authors'), year: text(form, 'year'),
          source: text(form, 'source'), url: text(form, 'url'), kind: text(form, 'kind') || 'other',
          note: text(form, 'note'),
        })
        say('Reference added', 'good')
        setVersion((v) => v + 1)
        await changed()
      })
    }}>
      <Field label="Title"><input name="title" required maxLength={400} /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Authors"><input name="authors" maxLength={400} /></Field>
        <Field label="Year"><input name="year" maxLength={20} /></Field>
        <Field label="Source" hint="Journal, book, site or publisher"><input name="source" maxLength={400} /></Field>
        <Field label="Kind"><select name="kind" defaultValue="journal">{KINDS.map((k) => <option key={k} value={k}>{words(k)}</option>)}</select></Field>
      </div>
      <Field label="URL"><input name="url" type="url" maxLength={600} /></Field>
      <Field label="Note"><textarea name="note" rows={2} maxLength={1000} /></Field>
      <Problem>{error}</Problem>
      <button className="btn-main" disabled={busy}>{busy ? 'Adding…' : 'Add reference'}</button>
    </form>
  )
}

function References({ paper, changed }: { paper: Paper; changed: () => Promise<unknown> }) {
  const { busy, error, run } = useAction()
  const say = useNotify()
  const [asked, setAsked] = useState<Reference>()
  const [importError, setImportError] = useState<string>()
  const [importing, setImporting] = useState(false)

  const remove = async (ref: Reference) => {
    setAsked(undefined)
    await run(async () => {
      await call(`/academic/references/${ref.id}`, 'DELETE')
      say('Reference removed and citations renumbered', 'good')
      await changed()
    })
  }
  const importProject = async () => {
    setImporting(true)
    setImportError(undefined)
    try {
      const before = paper.references.length
      const after = await call<Paper>(`/academic/papers/${paper.id}/references/from-project`, 'POST')
      const added = after.references.length - before
      say(added ? `${added} project ${added === 1 ? 'artifact' : 'artifacts'} added` : 'No new project artifacts to add', added ? 'good' : 'dim')
      await changed()
    } catch (e) {
      setImportError((e as Error).message)
    } finally {
      setImporting(false)
    }
  }

  return (
    <div className="space-y-4">
      <Panel title={`References (${paper.references.length})`}>
        <p className="text-dim">Reference numbers follow this list. Models receive reference ids and may only cite references already added here; they cannot add a new reference themselves.</p>
        <Problem>{error}</Problem>
        {paper.references.length === 0 && <div className="mt-3"><Empty>No references yet. Add exact library quotes, import linked project artifacts, or type a reference by hand below.</Empty></div>}
        <ol className="mt-3 divide-y divide-line/60">
          {paper.references.map((r) => (
            <li key={r.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
              <div className="min-w-0 space-y-1">
                <p className="font-medium break-words">[{r.number}] {r.title}</p>
                <p className="break-words text-dim">{r.formatted}</p>
                <p className="break-words text-xs text-dim">{words(r.kind)}{r.page !== null ? ` · page ${r.page}` : ''}{r.document_id ? ' · from the document library' : r.artifact_id ? ' · from project evidence' : ''}</p>
                {r.url && <p className="break-all text-xs text-dim">{r.url}</p>}
                {r.quote && <blockquote className="mt-1 border-l-2 border-accent pl-3 text-xs break-words">“{r.quote}”</blockquote>}
                {r.note && <p className="text-xs text-dim">{r.note}</p>}
              </div>
              <button type="button" className="btn border-bad/50 text-bad shrink-0" disabled={busy} aria-label={`Delete reference ${r.number}`} onClick={() => setAsked(r)}>Delete</button>
            </li>
          ))}
        </ol>
      </Panel>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Panel title="Add from the document library">
          <LibraryReferenceForm paper={paper} docs={paper.library_documents} changed={changed} />
        </Panel>
        <div className="space-y-4">
          <Panel title="Add project evidence as references">
            {!paper.project_id && <p className="text-dim">Link this paper to a Dagsmith project in Paper details to cite its artifacts.</p>}
            {paper.project_id && (
              <div className="space-y-3">
                <p className="text-dim">Each latest artifact type in the linked project becomes one project reference. Repeat after new artifacts are created; existing artifact references are not duplicated.</p>
                <Problem>{importError}</Problem>
                <button type="button" className="btn" disabled={importing} onClick={() => void importProject()}>{importing ? 'Adding…' : 'Add project artifacts'}</button>
                {paper.evidence.length > 0 && <ul className="list-disc space-y-1 pl-5 break-words text-dim marker:text-dim">
                  {paper.evidence.map((e) => <li key={e.id}>{words(e.type.replace(/([a-z])([A-Z])/g, '$1 $2'))}, version {e.version}</li>)}
                </ul>}
              </div>
            )}
          </Panel>
          <Panel title="Add a reference by hand">
            <ManualReferenceForm paper={paper} changed={changed} />
          </Panel>
        </div>
      </div>
      {asked && <Confirm title={`Delete reference ${asked.number}?`} yes="Delete reference" danger onYes={() => void remove(asked)} onNo={() => setAsked(undefined)}>
        “{asked.title}” leaves the list. Later references move up one number and citation markers in every chapter are renumbered. This cannot be undone.</Confirm>}
    </div>
  )
}

function ExportPreview({ paper }: { paper: Paper }) {
  const { busy, error, run } = useAction()
  const [saved, setSaved] = useState(false)
  const wordsCount = [...paper.chapters.map((c) => c.content), paper.abstract].join(' ').trim().split(/\s+/).filter(Boolean).length
  const download = (format: string) => run(async () => {
    setSaved(false)
    await downloadFile(`/academic/papers/${paper.id}/export?format=${format}`, `${safeName(paper.title)}.${format}`)
    setSaved(true)
  })
  return (
    <div className="space-y-4">
      <Panel title="Download">
        <p className="text-dim">Files are made on this computer from the saved chapters and references. HTML opens in a browser and prints cleanly. DOCX opens in Word or LibreOffice. The PDF uses built-in Times fonts and covers Windows Latin characters; use HTML print for other scripts.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" className="btn-main" disabled={busy} onClick={() => void download('docx')}>Download DOCX</button>
          <button type="button" className="btn" disabled={busy} onClick={() => void download('pdf')}>Download PDF</button>
          <button type="button" className="btn" disabled={busy} onClick={() => void download('html')}>Download HTML</button>
          <button type="button" className="btn" disabled={busy} onClick={() => void download('md')}>Download Markdown</button>
        </div>
        <Problem>{error}</Problem>
        {saved && <p role="status" className="mt-2 text-xs text-dim">Download started.</p>}
        {paper.chapters.length === 0 && <p className="mt-3 text-warn">There are no chapters yet. The export still contains the title page and abstract.</p>}
        {paper.chapters.some((c) => !c.content.trim()) && <p className="mt-2 text-warn">Some chapters have no text yet and export a placeholder.</p>}
      </Panel>
      <Panel title="Preview">
        <div className="space-y-1 text-xs text-dim">
          <p>{paper.chapters.length} chapters · {paper.chapters.filter((c) => c.content.trim()).length} with text · {paper.references.length} references · {wordsCount.toLocaleString()} words</p>
        </div>
        <article className="mx-auto mt-4 max-w-3xl rounded-md border border-line bg-paper/60 p-6 leading-relaxed">
          <header className="space-y-2 border-b border-line pb-5 text-center">
            <h2 className="font-display text-2xl leading-snug">{paper.title}</h2>
            {paper.author && <p>{paper.author}</p>}
            {paper.institution && <p className="text-dim">{paper.institution}</p>}
            {paper.department && <p className="text-dim">{paper.department}</p>}
            {paper.degree && <p className="text-dim">{paper.degree}</p>}
            {paper.advisor && <p className="text-dim">Advisor: {paper.advisor}</p>}
          </header>
          {paper.abstract.trim() && <section className="mt-5">
            <h3 className="text-lg font-semibold">Abstract</h3>
            <p className="mt-1 whitespace-pre-line">{paper.abstract}</p>
            {paper.keywords.length > 0 && <p className="mt-2 italic text-dim">Keywords: {paper.keywords.join(', ')}</p>}
          </section>}
          {paper.chapters.map((c, i) => (
            <section key={c.id} className="mt-6 border-t border-line pt-5">
              <h3 className="text-lg font-semibold">{i + 1}. {c.title}</h3>
              {c.content.trim()
                ? <div className="mt-2 space-y-3 whitespace-pre-wrap">{c.content}</div>
                : <p className="mt-2 italic text-dim">No text yet.</p>}
            </section>
          ))}
          {paper.references.length > 0 && <section className="mt-6 border-t border-line pt-5">
            <h3 className="text-lg font-semibold">References</h3>
            <ol className="mt-2 space-y-1">
              {paper.references.map((r) => <li key={r.id} className="break-words">{paper.citation_style === 'IEEE' ? `[${r.number}] ` : `${r.number}. `}{r.formatted}</li>)}
            </ol>
          </section>}
        </article>
      </Panel>
    </div>
  )
}

function PaperWorkspace({ id, listChanged }: { id: string; listChanged: () => Promise<unknown> }) {
  const projects = useLoad<Project[]>('/projects')
  const paper = useLoad<Paper>(`/academic/papers/${id}`)
  const [tab, setTab] = useState('details')
  const [asking, setAsking] = useState(false)
  const { busy, error, run } = useAction()
  const changed = async () => { await paper.reload(); await listChanged() }

  if (!paper.data) {
    return (
      <Page art="academic" title="Academic paper" action={<a className="btn" href="#/academic">All papers</a>}>
        <Problem retry={() => void paper.reload()}>{paper.error}</Problem>
        {!paper.error && <Loading what="Loading paper" />}
      </Page>
    )
  }
  const p = paper.data
  const removePaper = async () => {
    setAsking(false)
    await run(async () => {
      await call(`/academic/papers/${p.id}`, 'DELETE')
      await listChanged()
      location.hash = '#/academic'
    })
  }
  return (
    <Page art="academic" title={p.title}
      about={`${typeName(p.paper_type)} · ${p.citation_style}${p.author ? ` · ${p.author}` : ''}${p.project_name ? ` · linked to ${p.project_name}` : ' · no linked project'}`}
      action={<>
        <a className="btn" href="#/academic">All papers</a>
        <button type="button" className="btn border-bad/50 text-bad" disabled={busy} onClick={() => setAsking(true)}>Delete paper</button>
      </>}>
      <Problem>{error}</Problem>
      <Tabs label="Paper sections" value={tab} onChange={setTab} tabs={[
        { id: 'details', label: 'Paper details', content: <Overview paper={p} projects={projects.data} changed={changed} /> },
        { id: 'chapters', label: 'Chapters', note: <span className="text-xs text-dim">{p.chapters.length}</span>,
          content: <Chapters paper={p} changed={changed} /> },
        { id: 'references', label: 'References', note: <span className="text-xs text-dim">{p.references.length}</span>,
          content: <References paper={p} changed={changed} /> },
        { id: 'export', label: 'Preview and export', content: <ExportPreview paper={p} /> },
      ]} />
      {asking && <Confirm title="Delete this paper?" yes="Delete paper" danger onYes={() => void removePaper()} onNo={() => setAsking(false)}>
        “{p.title}”, all chapters and all references leave the database. Project artifacts and library documents are not changed. This cannot be undone.</Confirm>}
    </Page>
  )
}

export function Academic({ id }: { id?: string }) {
  const papers = useLoad<PaperSummary[]>('/academic/papers')
  const projects = useLoad<Project[]>('/projects')
  if (id) return <PaperWorkspace key={id} id={id} listChanged={papers.reload} />
  return <PaperList papers={papers} projects={projects} />
}
