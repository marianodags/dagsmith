import { useMemo, useState, type ReactNode } from 'react'
import type { Artifact } from '../api'
import { Empty, Field, Loading, Problem, typeName, words } from '../ui'

/** Search stays within the loaded project and includes older artifact versions. */
export function ArtifactNavigator({ project, artifacts, error, retry, onOpen, children }: {
  project: string; artifacts?: Artifact[]; error?: string; retry: () => void; onOpen: () => void; children: ReactNode
}) {
  const [query, setQuery] = useState('')
  const terms = useMemo(() => query.trim().toLowerCase().split(/\s+/).filter(Boolean), [query])
  const searching = terms.length > 0
  // Serialize saved content once per loaded project while search is open.
  const index = useMemo(() => searching && artifacts ? artifacts.map((a) => ({
    artifact: a,
    text: `${typeName(a.type)} ${a.author} ${words(a.state)} version ${a.version} ${JSON.stringify(a.content)}`.toLowerCase(),
  })) : [], [artifacts, searching])
  const matches = useMemo(() => {
    return index.filter(({ text }) => terms.every((term) => text.includes(term))).map(({ artifact }) => artifact)
  }, [index, terms])
  return <div className="space-y-3">
    <Field label="Search project artifacts" hint="Search titles, versions and saved content.">
      <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Find an artifact"
        onKeyDown={(e) => { if (e.key === 'Escape') setQuery('') }} />
    </Field>
    {!terms.length ? children : <>
      <button type="button" className="btn-quiet" onClick={() => setQuery('')}>Clear search</button>
      <Problem retry={retry}>{error}</Problem>
      {!artifacts && !error && <Loading what="Loading project artifacts" />}
      {artifacts && <>
        <p role="status" className="text-xs text-dim">{matches.length} matching {matches.length === 1 ? 'version' : 'versions'}{matches.length > 100 ? ' · showing the first 100' : ''}</p>
        {!matches.length ? <Empty>Try a different term or clear the search.</Empty> : <ul className="divide-y divide-line">
          {matches.slice(0, 100).map((a) => <li key={a.id}>
            <a className="block rounded px-2 py-2 hover:bg-raised focus-visible:-outline-offset-2" onClick={onOpen}
              href={`#/workspace/${encodeURIComponent(project)}/${encodeURIComponent(a.id)}`}>
              <span className="block font-medium">{typeName(a.type)} · v{a.version}</span>
              <span className="block text-xs text-dim">{a.author} · {words(a.state)}</span>
            </a>
          </li>)}
        </ul>}
      </>}
    </>}
  </div>
}
