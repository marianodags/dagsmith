import { memo, type ReactNode } from 'react'
import { useNotify } from '../ui'
import { Icon } from './Icon'

export function Copy({ text, label = 'Copy' }: { text: string; label?: string }) {
  const say = useNotify()
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      say('Copied', 'good')
    } catch {
      say('The browser did not allow copying. Select the text and copy it yourself.', 'bad')
    }
  }
  return <button type="button" className="btn-quiet text-xs" onClick={() => void copy()}><Icon name="copy" />{label}</button>
}

const INLINE = /`([^`\n]+)`|(?<![\w*])\*\*(?=\S)(.+?)(?<=\S)\*\*|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)|https?:\/\/[^\s<>"'`]*[^\s<>"'`.,;:!?)\]*]/g

/** The address itself is the text, so a link cannot pretend to go somewhere else. Look-alike letters are not linked at all. */
const link = (url: string): ReactNode => (/^[!-~]+$/.test(url) ? <a className="link break-all underline underline-offset-2" href={url} target="_blank" rel="noreferrer">{url}</a> : url)

function inline(text: string): ReactNode[] {
  const out: ReactNode[] = []
  let at = 0
  for (const m of text.matchAll(INLINE)) {
    const [all, code, bold, name, url] = m
    out.push(text.slice(at, m.index))
    out.push(<span key={m.index}>{code ? <code className="rounded bg-ink px-1 font-mono text-xs">{code}</code> : bold ? <strong className="font-semibold">{inline(bold)}</strong>
      : url ? <>{name} ({link(url)})</> : link(all)}</span>)
    at = m.index + all.length
  }
  return [...out, text.slice(at)]
}

type Block = { kind: 'text' | 'heading'; text: string } | { kind: 'code'; text: string; lang: string } | { kind: 'list'; ordered: boolean; indent: number; items: { n?: number; text: string }[] }

function blocks(text: string): Block[] {
  const out: Block[] = []
  const lines = text.replaceAll('\r\n', '\n').split('\n')
  let open: Block | undefined // what the next plain line belongs to
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    const fence = /^\s*(`{3,})\s*([^\s`]*)[^`]*$/.exec(line)
    const item = /^(\s*)(?:[-*+•]|(\d{1,9})[.)])\s+(.+)$/.exec(line)
    const heading = /^#{1,6}\s+(.+)$/.exec(line)
    if (fence) {
      const code: string[] = []
      while (++i < lines.length && !(lines[i].trim().startsWith(fence[1]) && /^`+$/.test(lines[i].trim()))) code.push(lines[i])
      out.push({ kind: 'code', lang: fence[2], text: code.join('\n') })
      open = undefined
    } else if (!line.trim()) open = undefined
    else if (heading) {
      out.push({ kind: 'heading', text: heading[1] })
      open = undefined
    } else if (item) {
      const next = { n: item[2] ? Number(item[2]) : undefined, text: item[3] }
      const ordered = !!item[2], indent = item[1].length
      if (open?.kind === 'list' && open.ordered === ordered && open.indent === indent) open.items.push(next)
      else out.push(open = { kind: 'list', ordered, indent, items: [next] })
    } else if (open?.kind === 'list' && /^\s/.test(line)) open.items.at(-1)!.text += `\n${line.trim()}`
    else if (open?.kind === 'text') open.text += `\n${line}`
    else out.push(open = { kind: 'text', text: line })
  }
  return out
}

/** Small Markdown as React elements, never as HTML. Anything it does not know stays as it was written. */
export const Prose = memo(({ text }: { text: string }) => (
  <div className="space-y-2 break-words">
    {blocks(text).map((b, i) => {
      if (b.kind === 'code') return (
        <div key={i}><div className="flex items-center justify-between gap-2"><span className="label font-mono">{b.lang || 'code'}</span><Copy text={b.text} label="Copy code" /></div>
          <pre className="code" tabIndex={0}><code>{b.text}</code></pre></div>
      )
      if (b.kind === 'list') {
        const List = b.ordered ? 'ol' : 'ul'
        return <List key={i} className={`space-y-1 marker:text-dim ${b.ordered ? 'list-decimal' : 'list-disc'} ${b.indent ? 'pl-10' : 'pl-5'}`}>
          {b.items.map((x, n) => <li key={n} value={x.n} className="whitespace-pre-wrap">{inline(x.text)}</li>)}</List>
      }
      return <p key={i} className={`whitespace-pre-wrap ${b.kind === 'heading' ? 'font-semibold' : ''}`}>{inline(b.text)}</p>
    })}
  </div>
))
