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
  return <div className="mt-3 space-y-3 border-t border-line pt-3">
    <Problem retry={reload}>{error}</Problem>
    {!data && !error && <Loading what="Loading portfolio" />}
    {data && <>
      <p className="rounded-md border border-line bg-ink/25 p-3 text-sm text-dim">{data.notice}</p>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-dim">{study ? `${data.study.length} study topics` : `${data.sections.length} evidence sections`}</p>
        <div className="flex flex-wrap gap-2">
        <button type="button" className="btn" aria-pressed={study} onClick={() => setStudy(!study)}>{study ? 'Hide study mode' : 'Study mode'}</button>
        <button type="button" className="btn-main" disabled={action.busy} onClick={() => void action.run(() => downloadFile(`/projects/${projectId}/portfolio/markdown`, 'engineering-portfolio.md'))}>Download portfolio</button>
        </div>
      </div>
      <Problem>{action.error}</Problem>
      {study ? data.study.map((s, i) => <article key={i} className="space-y-2 rounded-md border border-line bg-ink/20 p-3">
        <h3 className="font-medium">{s.topic}</h3><p className="whitespace-pre-wrap break-words text-sm">{s.explanation}</p>
        <p className="break-words border-t border-line pt-2 text-xs text-dim">Source · {s.source}</p>
      </article>) : data.sections.map((s, i) => <details key={i} className="rounded-md border border-line bg-ink/20 p-3">
        <summary className="cursor-pointer font-medium">{s.title}</summary>
        <ul className="mt-2 list-disc space-y-1 border-t border-line pt-2 pl-5 text-sm">{s.lines.map((l, j) => <li key={j} className="break-words">{l}</li>)}</ul>
        <p className="mt-2 break-words border-t border-line pt-2 text-xs text-dim">Source · {s.source}</p>
      </details>)}
    </>}
  </div>
}

export function Portfolio({ projects }: { projects?: Project[] }) {
  const [projectId, setProjectId] = useState('')
  return <Panel title="Project portfolio" action={<span className="text-xs text-dim">Assembled from saved project evidence</span>}>
    <p className="mb-3 max-w-prose text-sm text-dim">Review the portfolio and study guide assembled from saved project evidence.</p>
    <Field label="Portfolio project"><select value={projectId} onChange={(e) => setProjectId(e.target.value)}>
      <option value="">Choose a project</option>{projects?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
    </select></Field>
    {projectId && <Preview key={projectId} projectId={projectId} />}
  </Panel>
}
