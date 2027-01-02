import { useState } from 'react'
import { downloadFile, useLoad, type Project } from '../api'
import { Field, Loading, Panel, Problem, useAction } from '../ui'

type PortfolioData = {
  project_name: string; notice: string
  sections: { title: string; lines: string[]; source: string }[]
  study: { topic: string; explanation: string; source: string }[]
}

function Preview({ projectId }: { projectId: string }) {
  const { data, error, reload } = useLoad<PortfolioData>(`/projects/${projectId}/portfolio`)
  const [study, setStudy] = useState(false)
  const action = useAction()
  return <div className="mt-4 space-y-3">
    <Problem retry={reload}>{error}</Problem>
    {!data && !error && <Loading what="Loading portfolio" />}
    {data && <>
      <p className="text-sm text-dim">{data.notice}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn" aria-pressed={study} onClick={() => setStudy(!study)}>{study ? 'Hide study mode' : 'Study mode'}</button>
        <button type="button" className="btn-main" disabled={action.busy} onClick={() => void action.run(() => downloadFile(`/projects/${projectId}/portfolio/markdown`, 'engineering-portfolio.md'))}>Download portfolio</button>
      </div>
      <Problem>{action.error}</Problem>
      {study ? data.study.map((s, i) => <article key={i} className="rounded border border-line p-3">
        <h3 className="font-medium">{s.topic}</h3><p className="whitespace-pre-wrap break-words text-sm">{s.explanation}</p>
        <p className="mt-1 break-words text-xs text-dim">Source · {s.source}</p>
      </article>) : data.sections.map((s, i) => <details key={i} className="rounded border border-line p-3">
        <summary className="cursor-pointer font-medium">{s.title}</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">{s.lines.map((l, j) => <li key={j} className="break-words">{l}</li>)}</ul>
        <p className="mt-2 break-words text-xs text-dim">Source · {s.source}</p>
      </details>)}
    </>}
  </div>
}

export function Portfolio({ projects }: { projects?: Project[] }) {
  const [projectId, setProjectId] = useState('')
  return <Panel title="Project portfolio">
    <p className="mb-3 text-sm text-dim">Review a portfolio and study guide assembled from saved project evidence.</p>
    <Field label="Portfolio project"><select value={projectId} onChange={(e) => setProjectId(e.target.value)}>
      <option value="">Choose a project</option>{projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
    </select></Field>
    {projectId && <Preview key={projectId} projectId={projectId} />}
  </Panel>
}
