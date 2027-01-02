import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import type { ProjectWork } from '../api'
import { NAV } from '../navigation'
import { TASK } from '../ui'
import { Icon } from './Icon'

export type PaletteCommand = {
  id: string
  label: string
  hint: string
  group: 'Navigate' | 'Projects' | 'Tasks'
  keywords: string
  run: () => void
}

/** Commands are read-only navigation. Approvals and high-impact actions never live here. */
export function paletteCommands(projects: ProjectWork[] | undefined): PaletteCommand[] {
  const list: PaletteCommand[] = NAV.map(([path, label]) => ({
    id: `nav-${path || 'command'}`,
    label,
    hint: `Go to ${label.toLowerCase()}`,
    group: 'Navigate',
    keywords: `${label} ${path} page`.toLowerCase(),
    run: () => { location.hash = `#/${path}` },
  }))
  for (const p of projects ?? []) {
    list.push({
      id: `project-${p.id}`,
      label: p.name,
      hint: `Project - ${p.status.toLowerCase()}`,
      group: 'Projects',
      keywords: `${p.name} ${p.id} project`.toLowerCase(),
      run: () => { location.hash = `#/projects/${p.id}` },
    })
    for (const t of p.tasks.filter((x) => x.status === 'running' || x.status === 'failed' || x.status === 'blocked')) {
      list.push({
        id: `task-${t.id}`,
        label: t.title,
        hint: `${p.name} - ${TASK[t.status].label}`,
        group: 'Tasks',
        keywords: `${t.title} ${p.name} ${t.agent} task ${t.status}`.toLowerCase(),
        run: () => { location.hash = `#/projects/${p.id}/plan` },
      })
    }
  }
  return list
}

export function filterCommands(commands: PaletteCommand[], query: string): PaletteCommand[] {
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return commands.slice(0, 24)
  return commands.filter((c) => words.every((w) => `${c.label} ${c.hint} ${c.keywords}`.toLowerCase().includes(w))).slice(0, 30)
}

export function CommandPalette({ open, onClose, projects }: { open: boolean; onClose: () => void; projects?: ProjectWork[] }) {
  const box = useRef<HTMLDialogElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const chosenOption = useRef<HTMLLIElement>(null)
  const listId = useId()
  const optionId = (i: number) => `${listId}-option-${i}`
  const [query, setQuery] = useState('')
  const [chosen, setChosen] = useState(0)
  const commands = useMemo(() => paletteCommands(projects), [projects])
  const shown = useMemo(() => filterCommands(commands, query), [commands, query])

  useLayoutEffect(() => {
    const d = box.current
    if (!d) return
    const before = document.activeElement instanceof HTMLElement ? document.activeElement : null
    if (open && !d.open) {
      try { d.showModal?.() } catch { d.setAttribute('open', '') }
      if (!d.open) d.setAttribute('open', '')
      input.current?.focus()
    }
    return () => {
      if (d.open) { try { d.close() } catch { d.removeAttribute('open') } }
      if (before?.isConnected) before.focus()
    }
  }, [open])

  useEffect(() => { setChosen(0) }, [query])
  useEffect(() => { setChosen((i) => Math.min(i, Math.max(shown.length - 1, 0))) }, [shown.length])
  useEffect(() => { chosenOption.current?.scrollIntoView?.({ block: 'nearest' }) }, [chosen, query])

  const pick = (c: PaletteCommand | undefined) => {
    if (!c) return
    onClose()
    c.run()
  }
  const keys = (e: KeyboardEvent) => {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); onClose() }
    else if (e.key === 'ArrowDown') { e.preventDefault(); setChosen((i) => Math.min(i + 1, shown.length - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setChosen((i) => Math.max(i - 1, 0)) }
    else if (e.key === 'Enter') { e.preventDefault(); pick(shown[chosen]) }
  }
  const active = shown[chosen]

  return (
    <dialog ref={box} aria-label="Command palette" onCancel={(e) => { e.preventDefault(); onClose() }} onKeyDown={keys} onClick={(e) => { if (e.target === box.current) onClose() }}
      className="m-auto mt-[8dvh] max-h-[84dvh] w-[min(42rem,calc(100vw-2rem))] rounded-md border border-line bg-panel p-0 text-text shadow-2xl shadow-ink backdrop:bg-ink/75">
      {open && (
        <div className="flex max-h-[84dvh] flex-col">
          <div className="flex items-center gap-2 border-b border-line px-4 focus-within:border-accent">
            <Icon name="search" className="size-4 shrink-0 text-accent" />
            <input ref={input} autoFocus value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search commands, projects and tasks"
              role="combobox" aria-expanded="true" aria-autocomplete="list" aria-haspopup="listbox" aria-controls={listId}
              aria-activedescendant={active ? optionId(chosen) : undefined}
              placeholder="Search pages, projects and active tasks…" className="border-0 bg-transparent px-0 py-3.5 text-base shadow-none focus:outline-none" />
            <kbd className="shrink-0 rounded border border-line bg-ink px-1.5 font-mono text-[0.65rem] text-dim">Esc</kbd>
          </div>
          <ul id={listId} role="listbox" aria-label="Commands" className="min-h-0 flex-1 overflow-y-auto p-1.5">
            {!shown.length && <li role="presentation" className="px-3 py-6 text-center text-dim">{projects ? 'No page, project or active task matches that.' : 'No page matches that. Your projects are not loaded yet.'}</li>}
            {shown.map((c, i) => (
              <li key={c.id} id={optionId(i)} ref={i === chosen ? chosenOption : undefined} role="option" aria-selected={i === chosen}
                onMouseEnter={() => setChosen(i)} onClick={() => pick(c)}
                className={`flex cursor-pointer items-center justify-between gap-3 rounded-md px-3 py-2 text-left transition-colors ${i === chosen ? 'bg-raised text-text' : 'text-dim hover:bg-raised/60 hover:text-text'}`}>
                <span className="min-w-0"><span className="block truncate font-medium">{c.label}</span><span className="block truncate text-xs text-dim">{c.hint}</span></span>
                <span className="shrink-0 rounded border border-line px-1.5 py-0.5 font-mono text-[0.65rem] text-dim">{c.group}</span>
              </li>
            ))}
          </ul>
          <p className="border-t border-line px-4 py-2 text-xs text-dim">Navigation only. Approvals and high-impact actions stay in their workflow.</p>
        </div>
      )}
    </dialog>
  )
}
