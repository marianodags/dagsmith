import { useState, type FormEvent } from 'react'
import { useLoad } from '../../api'
import { Empty, Facts, Field, Loading, Panel, Problem, words } from '../../ui'
import { Table } from '../Table'

type Part = { library: string; name: string; description: string; keywords: string; datasheet: string; footprint: string; pins: number; has_simulation_model: boolean }
type Detail = Part & { pin_list: { number: string; name: string; type: string; unit: number }[]; units: number[]; extends: string }
type Chosen = { library: string; name: string }

const LIMIT = 100
const none = <span className="text-dim">Not given</span>
/** Only a web address becomes a link. KiCad's field can hold any text. */
const Datasheet = ({ text }: { text: string }) => !text ? none : /^https?:\/\/[^\s/]/i.test(text) ? <a className="link break-all" href={text} target="_blank" rel="noreferrer">{text}</a> : <span className="break-all">{text}</span>

function Results({ path, chosen, choose }: { path: string; chosen?: Chosen; choose: (c: Chosen) => void }) {
  const { data, error, reload } = useLoad<Part[]>(path)
  if (!data) return error ? <Problem retry={reload}>{error}</Problem> : <><Loading what="Searching" lines={5} /><p className="mt-2 text-dim">The first search reads all of KiCad's libraries. That can take ten seconds or more.</p></>
  if (!data.length) return <Empty>No part has all of these words. Try fewer or shorter ones.</Empty>
  return (
    <div className="space-y-2">
      <p role="status" className="text-dim">{data.length === LIMIT ? `The first ${LIMIT} parts are shown. Add a word to find fewer.` : `${data.length} ${data.length === 1 ? 'part' : 'parts'} found.`}</p>
      <div className="max-h-[40rem] overflow-auto" tabIndex={0} role="group" aria-label="Parts found, scrolls">
        <Table caption="" head={['Name', 'Description', 'Library', 'Pins']} rows={data.map((p) => {
          const on = chosen?.library === p.library && chosen.name === p.name
          return [<button type="button" aria-pressed={on} className={`text-left ${on ? 'font-semibold underline' : 'link'}`} onClick={() => choose({ library: p.library, name: p.name })}>{p.name}</button>, p.description || none, p.library, p.pins]
        })} />
      </div>
    </div>
  )
}

function One({ library, name }: Chosen) {
  const { data: p, error, reload } = useLoad<Detail>(`/electronics/parts/${encodeURIComponent(library)}/${encodeURIComponent(name)}`)
  if (!p) return error ? <Problem retry={reload}>{error}</Problem> : <Loading what="Reading the part" lines={6} />
  const several = p.units.length > 1
  return (
    <div className="space-y-4">
      <h3 className="break-words text-base font-semibold">{p.name}</h3>
      <Facts rows={[['Description', p.description || none], ['Keywords', p.keywords || none], ['Library', p.library], ...(p.extends ? [['Same drawing and pins as', p.extends] as [string, string]] : []),
        ['Footprint', p.footprint ? <span className="break-all font-mono text-xs">{p.footprint}</span> : none], ['Datasheet', <Datasheet text={p.datasheet} />], ['Units in one part', p.units.length], ['Simulation model', p.has_simulation_model ? 'KiCad names one' : 'None']]} />
      <p className={p.has_simulation_model ? 'text-dim' : 'text-warn'}>{p.has_simulation_model
        ? 'The model that KiCad names is often only the general kind, such as "a diode", without the values of this part. Dagsmith does not load it: write the .model lines from the maker into your netlist.'
        : 'KiCad has no simulation model for this part, so it cannot be simulated as this part. A similar general part in a netlist gives the result of that general part.'}</p>
      {p.pin_list.length ? <div className="max-h-96 overflow-auto" tabIndex={0} role="group" aria-label="Pins, scrolls">
        <Table caption={`Pins (${p.pins})`} head={['Number', 'Name', 'Type', ...(several ? ['Unit'] : [])]} rows={p.pin_list.map((x) => [x.number, x.name ? <span className="font-mono text-xs">{x.name}</span> : <span className="text-dim">No name</span>, words(x.type), ...(several ? [x.unit || 'All'] : [])])} />
      </div> : <p className="text-dim">This part has no pins in KiCad's library.</p>}
      {p.pin_list.some((x) => x.name.includes('~{')) && <p className="text-dim">{'~{X}'} is KiCad's way to write a line over the name X. Such a pin usually works when it is low.</p>}
    </div>
  )
}

/** Looks up parts in the libraries of the KiCad on this computer. */
export function Parts() {
  const [path, setPath] = useState(''), [chosen, choose] = useState<Chosen>()
  const search = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    choose(undefined)
    setPath(`/electronics/parts?${new URLSearchParams({ q: String(form.get('q')).trim(), library: String(form.get('library')).trim(), limit: String(LIMIT) })}`)
  }
  return (
    <div className="space-y-5">
      <Panel title="Look up a part">
        <form role="search" onSubmit={search} className="grid items-end gap-3 lg:grid-cols-[2fr_1fr_auto]">
          <Field label="Name or words"><input name="q" type="search" maxLength={100} placeholder="n-channel mosfet" /></Field>
          <Field label="Library, if you know it"><input name="library" maxLength={100} placeholder="Transistor_FET" /></Field>
          <button className="btn-main">Search</button>
        </form>
        <p className="mt-3 text-dim">These are the libraries that come with KiCad, made by its volunteers. They are not a maker's datasheet and can be wrong. Check pins, footprint and limits in the maker's datasheet before you buy or build.</p>
      </Panel>
      {path && <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel title="Parts"><Results path={path} chosen={chosen} choose={choose} /></Panel>
        <Panel title="Chosen part">{chosen ? <One {...chosen} /> : <p className="text-dim">Choose a part from the list to see its pins.</p>}</Panel>
      </div>}
    </div>
  )
}
