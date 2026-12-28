import type { ReactNode } from 'react'
import { List, useNotify } from '../ui'
import { Icon } from './Icon'

/** Rows of facts. The first cell names the row. Scrolls inside its own box when it is too wide. */
export const Table = ({ caption, head, rows }: { caption: string; head: string[]; rows: ReactNode[][] }) => (
  <div className="overflow-x-auto">
    <table className="w-full text-left">
      {caption && <caption className="pb-1 text-left font-semibold">{caption}</caption>}
      <thead className="text-xs text-dim"><tr>{head.map((h) => <th key={h} scope="col" className="py-1 pr-4 font-medium">{h}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => (
        <tr key={i} className="border-t border-line align-top">
          {r.map((x, j) => (j ? <td key={j} className="py-1.5 pr-4">{x}</td> : <th key={j} scope="row" className="py-1.5 pr-4 font-medium">{x}</th>))}
        </tr>
      ))}</tbody>
    </table>
  </div>
)

/** A list that folds when it is long. Never use it for warnings. */
export const FoldedList = ({ title, items }: { title: string; items: ReactNode[] }) =>
  items.length <= 6 ? <List title={title} items={items} /> : (
    <details>
      <summary className="font-semibold">{title} <span className="font-normal text-dim">({items.length})</span></summary>
      <ul className="mt-1 list-disc space-y-1 break-words pl-5 marker:text-dim">{items.map((x, i) => <li key={i}>{x}</li>)}</ul>
    </details>
  )

/** An identifier, path or hash with a copy button. `what` names it for a screen reader. */
export function Copyable({ text, what }: { text: string; what: string }) {
  const say = useNotify()
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      say(`Copied the ${what}`, 'good')
    } catch {
      say(`The browser did not copy the ${what}. Select it and copy it yourself`, 'bad')
    }
  }
  return (
    <span className="inline-flex max-w-full items-start gap-1">
      <span className="min-w-0 break-all font-mono text-xs leading-5">{text}</span>
      <button type="button" className="shrink-0 rounded p-0.5 text-dim hover:text-text" aria-label={`Copy the ${what}`} onClick={copy}><Icon name="copy" /></button>
    </span>
  )
}
