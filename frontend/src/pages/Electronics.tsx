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
  return (
    <Page art="electronics" title="Electronics" about="Simulate a circuit, compare results, and see which tools work here.">
      <Tabs label="Electronics" value={tab ?? ''} onChange={(id) => { location.hash = `#/electronics/${id}` }} tabs={[
        { id: 'simulate', label: 'Simulate', content: <Simulate draft={draft} set={setDraft} /> },
        { id: 'results', label: 'Results', content: <History id={item} /> },
        { id: 'compare', label: 'Compare', content: <Compare key={item} first={item} /> },
        { id: 'parts', label: 'Parts', content: <Parts /> },
        { id: 'studio', label: 'Embedded studio', content: <Studio designId={item} /> },
        { id: 'board', label: 'Board', content: <Board /> },
        { id: 'reference', label: 'Reference project', content: <Reference name="power-supply" /> },
        { id: 'tools', label: 'Tools', content: <Tools /> },
        { id: 'choose', label: 'Choose a tool', content: <Choose /> },
      ]} />
    </Page>
  )
}
