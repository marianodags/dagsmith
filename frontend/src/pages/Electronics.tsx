import { useState } from 'react'
import { Board } from '../components/electronics/Board'
import { Choose, Tools } from '../components/electronics/Tools'
import { Compare, History } from '../components/electronics/History'
import { Parts } from '../components/electronics/Parts'
import { Reference } from '../components/electronics/Reference'
import { Simulate, type Draft } from '../components/electronics/Simulate'
import { Studio } from '../components/electronics/Studio'
import { Page, Tabs } from '../ui'

/** `#/electronics/<tab>/<item>`. The item is a run. */
export function Electronics({ tab, item }: { tab?: string; item?: string }) {
  const [draft, setDraft] = useState<Draft>()
  const groups = [
    { id: 'circuit', title: 'Circuit workbench', about: 'Build a circuit, run a supported simulation, and inspect the saved results.', tabs: ['simulate', 'results', 'compare', 'parts'] },
    { id: 'embedded', title: 'Embedded and fabrication', about: 'Create a digital reference design, generate a PCB, and inspect the recorded checks.', tabs: ['studio', 'board'] },
    { id: 'reference', title: 'Reference and tools', about: 'Review a reference design and the locally detected engineering tools.', tabs: ['reference', 'tools', 'choose'] },
  ] as const
  const group = groups.find((g) => g.tabs.some((id) => id === tab)) ?? groups[0]
  const tabs = [
    { id: 'simulate', label: 'Simulate', content: <Simulate draft={draft} set={setDraft} /> },
    { id: 'results', label: 'Results', content: <History id={item} /> },
    { id: 'compare', label: 'Compare', content: <Compare key={item} first={item} /> },
    { id: 'parts', label: 'Parts', content: <Parts /> },
    { id: 'studio', label: 'Embedded studio', content: <Studio designId={item} /> },
    { id: 'board', label: 'Board', content: <Board /> },
    { id: 'reference', label: 'Reference project', content: <Reference name="power-supply" /> },
    { id: 'tools', label: 'Tools', content: <Tools /> },
    { id: 'choose', label: 'Choose a tool', content: <Choose /> },
  ]
  return (
    <Page art="electronics" title="Electronics" about="Simulate a circuit, compare results, and see which tools work here.">
      <section className="overflow-hidden rounded-md border border-line bg-panel/60" aria-label={group.title}>
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line px-3 py-2.5 sm:px-4">
          <div><h2>{group.title}</h2><p className="text-xs text-dim">{group.about}</p></div>
          <nav aria-label="Electronics areas" className="flex flex-wrap gap-1">
            {groups.map((g) => <button key={g.id} type="button" aria-pressed={g.id === group.id}
              className="btn-quiet min-h-9 px-2.5 text-xs aria-pressed:bg-raised aria-pressed:text-text"
              onClick={() => { location.hash = `#/electronics/${g.tabs[0]}` }}>{g.title}</button>)}
          </nav>
        </div>
        <div className="p-2 sm:p-3">
          <Tabs label={`${group.title} tabs`} value={tab ?? ''} onChange={(id) => { location.hash = `#/electronics/${id}` }} tabs={tabs.filter((t) => group.tabs.some((id) => id === t.id))} />
        </div>
      </section>
    </Page>
  )
}
