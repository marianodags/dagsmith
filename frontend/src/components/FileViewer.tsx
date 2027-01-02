import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useLoad, type ProjectFile } from '../api'
import { Empty, Loading, Problem, useAction, useNotify } from '../ui'

const size = (bytes: number) => (bytes < 1024 ? `${bytes} bytes` : `${(bytes / 1024).toFixed(1)} KB`)

// --- coloring ---

const COLOR: Record<string, string> = { comment: 'text-dim', string: 'text-good', number: 'text-warn', word: 'text-accent' }
const C = {
  rule: /(?<comment>\/\/.*|\/\*[^]*?(?:\*\/|(?![^])))|(?<string>"[^"\\\n]*(?:\\.[^"\\\n]*)*"?|'[^'\\\n]*(?:\\.[^'\\\n]*)*'?)|(?<word>#[ \t]*\w+|[A-Za-z_]\w*)|(?<number>\d[\w.']*)/g,
  words: new Set(('#include #define #if #ifdef #ifndef #else #elif #endif #pragma #undef #error auto bool break case catch char class const constexpr continue default delete do double else enum explicit extern '
    + 'false final float for if inline int long namespace new nullptr operator override private protected public return short signed sizeof static struct switch template this throw true try typedef typename '
    + 'union unsigned using virtual void volatile while uint8_t uint16_t uint32_t uint64_t int8_t int16_t int32_t int64_t size_t').split(' ')),
}
const LANGUAGE: Record<string, { rule: RegExp; words?: Set<string> }> = {
  c: C, h: C, cpp: C,
  py: {
    rule: /(?<comment>#.*)|(?<string>"""[^]*?(?:"""|(?![^]))|'''[^]*?(?:'''|(?![^]))|"[^"\\\n]*(?:\\.[^"\\\n]*)*"?|'[^'\\\n]*(?:\\.[^'\\\n]*)*'?)|(?<word>[A-Za-z_]\w*)|(?<number>\d[\w.]*)/g,
    words: new Set(('False None True and as assert async await break case class continue def del elif else except finally for from global if import in is lambda match nonlocal not or pass raise return try while with yield').split(' ')),
  },
  json: { rule: /(?<word>"[^"\\\n]*(?:\\.[^"\\\n]*)*"(?=\s*:)|\b(?:true|false|null)\b)|(?<string>"[^"\\\n]*(?:\\.[^"\\\n]*)*"?)|(?<number>-?\d[\d.eE+-]*)/g },
  ini: { rule: /(?<comment>^[ \t]*[;#].*)|(?<word>^[ \t]*\[[^\]\n]*\]|^[^=\n;#[]+(?==))/gm },
}
// Each colored word is an element on the page. Above this size the plain text stays fast.
const COLOR_LIMIT = 100_000

/** Text pieces for React, never HTML. Joined together they are exactly `text`. */
export function colored(text: string, path: string): ReactNode[] {
  const language = LANGUAGE[path.split('.').pop()!.toLowerCase()]
  if (!language || text.length > COLOR_LIMIT) return [text]
  const out: ReactNode[] = []
  let at = 0
  for (const m of text.matchAll(language.rule)) {
    const kind = Object.keys(m.groups!).find((k) => m.groups![k] !== undefined)!
    if (kind === 'word' && language.words && !language.words.has(m[0].replace(/[ \t]/g, ''))) continue
    out.push(text.slice(at, m.index), <span key={m.index} className={COLOR[kind]}>{m[0]}</span>)
    at = m.index + m[0].length
  }
  return [...out, text.slice(at)]
}

// --- one file ---

function OneFile({ projectId, path }: { projectId: string; path: string }) {
  const file = useLoad<{ path: string; text: string }>(`/projects/${projectId}/file?path=${encodeURIComponent(path)}`)
  const { busy, error, run } = useAction()
  const say = useNotify()
  const raw = file.data?.text
  const text = raw?.replace(/\r\n?/g, '\n')
  const shown = useMemo(() => text && colored(text, path), [text, path])
  const lines = text === undefined ? 0 : text.split('\n').length - (text.endsWith('\n') ? 1 : 0)
  const download = () => {
    const url = URL.createObjectURL(new Blob([raw!], { type: 'text/plain;charset=utf-8' }))
    Object.assign(document.createElement('a'), { href: url, download: path.split('/').pop()! }).click()
    setTimeout(() => URL.revokeObjectURL(url))
  }
  return (
    <section aria-label={path} className="min-w-0 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="min-w-0 break-all font-mono text-xs">{path}</h2>
        <div className="flex gap-2">
          <button type="button" className="btn" disabled={raw === undefined || busy} onClick={() => run(async () => { await navigator.clipboard.writeText(raw!); say('File text copied', 'good') })}>Copy</button>
          <button type="button" className="btn" disabled={raw === undefined} onClick={download}>Download</button>
        </div>
      </div>
      <Problem>{error}</Problem>
      <Problem retry={file.reload}>{file.error}</Problem>
      {text === undefined ? !file.error && <Loading what="Loading the file" lines={6} /> : !text ? <Empty>This file is empty.</Empty> : (
        <div className="code flex max-h-[70vh] gap-4" tabIndex={0} role="group" aria-label={`Text of ${path}`}>
          <pre aria-hidden className="shrink-0 select-none text-right text-dim">{Array.from({ length: lines }, (_, i) => i + 1).join('\n')}</pre>
          <pre className="grow">{shown}</pre>
        </div>
      )}
    </section>
  )
}

/** The text files that are in the project folder now. `path` opens one of them. */
export function FileViewer({ projectId, path, filter }: { projectId: string; path?: string; filter?: (path: string) => boolean }) {
  const files = useLoad<ProjectFile[]>(`/projects/${projectId}/files`)
  const [chosen, choose] = useState(path)
  const [look, again] = useState(0)
  useEffect(() => choose(path), [path])
  const folders = new Map<string, ProjectFile[]>()
  const visible = (files.data ?? []).filter((f) => !filter || filter(f.path))
  for (const f of visible) {
    const folder = f.path.split('/').slice(0, -1).join('/')
    folders.set(folder, [...(folders.get(folder) ?? []), f])
  }
  return (
    <div className="@container space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="max-w-prose text-dim">These are the files in the project folder now. They may differ from the version that was compiled. Only text files up to 1 MB are shown.</p>
        <button type="button" className="btn" onClick={() => { void files.reload(); again(look + 1) }}>Read the folder again</button>
      </div>
      <Problem retry={files.reload}>{files.error}</Problem>
      {!files.data && !files.error && <Loading what="Loading the file list" />}
      {files.data && !visible.length && <Empty>{filter ? 'No matching text files in this project.' : 'No text files yet. Specialists write them here when they finish a task.'}</Empty>}
      <div className="grid items-start gap-4 @2xl:grid-cols-[14rem_minmax(0,1fr)]">
        {folders.size > 0 && (
          <nav aria-label="Project files" className="max-h-[75vh] space-y-3 overflow-y-auto @max-2xl:max-h-60">
            {[...folders].map(([folder, list]) => (
              <div key={folder}>
                <h2 className="label break-all">{folder || 'Project folder'}</h2>
                <ul>
                  {list.map((f) => (
                    <li key={f.path}>
                      <button type="button" aria-current={f.path === chosen ? 'true' : undefined} onClick={() => choose(f.path)}
                        className="flex w-full items-baseline justify-between gap-2 rounded px-2 py-1 text-left font-mono text-xs text-dim hover:bg-raised hover:text-text focus-visible:-outline-offset-2 aria-[current]:bg-raised aria-[current]:text-text">
                        <span className="min-w-0 break-all">{f.path.split('/').pop()}</span><span className="shrink-0 text-dim">{size(f.bytes)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </nav>
        )}
        {chosen ? <OneFile key={`${projectId}/${chosen}/${look}`} projectId={projectId} path={chosen} /> : folders.size > 0 && <Empty>Choose a file to read it.</Empty>}
      </div>
    </div>
  )
}
