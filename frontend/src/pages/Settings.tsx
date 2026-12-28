import { useId, useState, type ReactNode } from 'react'
import { call, useLoad, type Agent, type Capability, type Completion, type ModelConfig, type Overview, type Provider, type Settings as AppSettings } from '../api'
import { reach } from '../components/StatusBar'
import { Badge, Confirm, Empty, Facts, Field, List, Loading, Page, Panel, Problem, useAction, useNotify, words } from '../ui'

const KINDS = {
  anthropic: ['Anthropic', 'https://api.anthropic.com/v1'],
  openai: ['OpenAI', 'https://api.openai.com/v1'],
  ollama: ['Ollama', 'http://127.0.0.1:11434/v1'],
  openai_compatible: ['OpenAI-compatible', ''],
} as const
type Kind = keyof typeof KINDS
const KEY = { keychain: 'Key saved in the Windows keychain', environment: 'Key read from the environment', none: 'No key' }

function ProviderRow({ p, changed }: { p: Provider; changed: () => Promise<unknown> }) {
  const { busy, error, run, submit } = useAction()
  const say = useNotify()
  const [asking, setAsking] = useState(false)
  const [saves, setSaves] = useState(0) // a new form after each save, so the key does not stay in the box
  const saveKey = submit(async (form) => {
    await call(`/providers/${p.id}`, 'PATCH', { api_key: form.api_key })
    setSaves((n) => n + 1)
    say(form.api_key.trim() ? `Key for ${p.name} saved` : `Saved key for ${p.name} removed`, 'good')
    await changed()
  })
  return (
    <li className="space-y-2 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0"><p className="font-medium">{p.name}</p><p className="break-all font-mono text-xs text-dim">{p.base_url}</p>
          <p>Text goes to: <span className="font-medium">{reach(p)}</span></p><p className="text-dim">{KEY[p.key_source]}</p></div>
        <button type="button" className="btn" disabled={busy} aria-label={`Remove ${p.name}`} onClick={() => setAsking(true)}>Remove</button>
      </div>
      {asking && <Confirm title={`Remove ${p.name}?`} yes="Remove provider" danger onNo={() => setAsking(false)}
        onYes={() => { setAsking(false); void run(async () => { await call(`/providers/${p.id}`, 'DELETE'); await changed() }) }}>Its saved key is deleted too. You can add the provider again later.</Confirm>}
      {p.kind === 'ollama' && <p className={p.key_source === 'none' ? 'text-dim' : 'text-warn'}>
        {p.key_source === 'none' ? 'Ollama needs no key.' : 'Ollama needs no key. Leave the box empty and press Save key to remove this one.'}</p>}
      {(p.kind !== 'ollama' || p.key_source !== 'none') && <form key={`${p.key_source} ${saves}`} onSubmit={saveKey} className="flex gap-2">
        <input name="api_key" type="password" autoComplete="off" aria-label={`API key for ${p.name}`}
          placeholder={p.key_source === 'keychain' ? 'New key, or empty to remove it' : 'API key'} />
        <button className="btn shrink-0" disabled={busy}>Save key</button>
      </form>}
      <Problem>{error}</Problem>
    </li>
  )
}

function AddProvider({ changed }: { changed: () => Promise<unknown> }) {
  const [kind, setKind] = useState<Kind>('anthropic')
  const { busy, error, submit } = useAction()
  const [added, setAdded] = useState(0) // a new, closed form after each provider, so the key does not stay in the box
  const add = submit(async (form) => { await call('/providers', 'POST', { ...form, kind, api_key: form.api_key || null }); setAdded((n) => n + 1); await changed() })
  return (
    <details key={added} className="mt-3 border-t border-line pt-3">
      <summary className="cursor-pointer font-medium text-accent">Add a provider</summary>
      <form onSubmit={add} className="mt-3 space-y-3">
        <Field label="Type"><select value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
          {Object.entries(KINDS).map(([k, [label]]) => <option key={k} value={k}>{label}</option>)}</select></Field>
        <Field label="Name"><input key={kind} name="name" required maxLength={80} defaultValue={KINDS[kind][0]} /></Field>
        <Field label="Address" hint="Use https, except for servers on this computer"><input key={kind} name="base_url" required defaultValue={KINDS[kind][1]} /></Field>
        <Field label="API key" hint="Saved in the Windows keychain, never shown again"><input name="api_key" type="password" autoComplete="off" /></Field>
        <Problem>{error}</Problem>
        <button className="btn-main" disabled={busy}>Add provider</button>
      </form>
    </details>
  )
}

function ModelForm({ role, label, providers, current, changed }: { role: string; label?: string; providers: Provider[]; current?: ModelConfig; changed: () => Promise<unknown> }) {
  const [chosen, setChosen] = useState(current?.provider_id ?? providers[0].id)
  const provider = providers.find((p) => p.id === chosen) ?? providers[0]
  const [saved, setSaved] = useState(!!current)
  const [result, setResult] = useState<Completion>()
  const models = useLoad<string[]>(`/providers/${provider.id}/models`)
  const list = useId()
  const { busy, error, run, submit } = useAction()
  const price = (v: string) => (v === '' ? null : Number(v))
  const save = submit(async (f) => {
    await call(`/models/${role}`, 'PUT', { provider_id: provider.id, model: f.model, timeout_s: Number(f.timeout_s), max_retries: Number(f.max_retries), price_in: price(f.price_in), price_out: price(f.price_out) })
    setSaved(true)
    setResult(undefined)
    await changed()
  })
  const of = label ? ` for ${label}` : ''
  return (
    <form onSubmit={save} onChange={() => setSaved(false)} className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Provider" hint={`Text goes to: ${reach(provider)}`}><select value={provider.id} onChange={(e) => setChosen(e.target.value)}>
          {providers.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
        <Field label="Model" hint={models.error ? `Could not list models: ${models.error}` : models.data ? `${models.data.length} models found` : 'Looking for models…'}>
          <input name="model" list={list} required maxLength={160} defaultValue={current?.model} className="font-mono" /></Field>
        <Field label="Input price" hint="USD per million tokens, optional"><input name="price_in" type="number" min="0" step="any" defaultValue={current?.price_in ?? ''} /></Field>
        <Field label="Output price" hint="USD per million tokens, optional"><input name="price_out" type="number" min="0" step="any" defaultValue={current?.price_out ?? ''} /></Field>
        <Field label="Longest wait" hint="Seconds, 5 to 1800"><input name="timeout_s" type="number" required min={5} max={1800} defaultValue={current?.timeout_s ?? 300} /></Field>
        <Field label="Extra tries" hint="0 to 5, when the model does not answer"><input name="max_retries" type="number" required min={0} max={5} defaultValue={current?.max_retries ?? 2} /></Field>
      </div>
      <datalist id={list}>{models.data?.map((m) => <option key={m} value={m} />)}</datalist>
      <Problem>{error}</Problem>
      <div className="flex gap-2">
        <button className="btn-main" disabled={busy} aria-label={`Save model${of}`}>Save model</button>
        <button type="button" className="btn" disabled={busy || !saved} aria-label={busy ? undefined : `Test model${of}`} onClick={() => run(async () => { setResult(undefined); setResult(await call<Completion>(`/models/${role}/test`, 'POST')) })}>
          {busy ? 'Working…' : 'Test model'}</button>
      </div>
      {result?.used_fallback && <p className="text-warn">The model for this role did not answer. The default model answered instead.</p>}
      {result && <p role="status" className="break-words text-good">{result.model} answered: {result.text.slice(0, 200) || '(empty answer)'}</p>}
    </form>
  )
}

function RoleModels({ providers, configs, changed }: { providers: Provider[]; configs: ModelConfig[]; changed: () => Promise<unknown> }) {
  const agents = useLoad<Agent[]>('/agents')
  const [role, setRole] = useState('')
  const { busy, error, run } = useAction()
  const own = configs.filter((m) => m.role !== 'default')
  const names = new Map([['assistant', 'Assistant'], ['knowledge', 'Knowledge answers'], ...(agents.data ?? []).filter((a) => a.ready).map((a): [string, string] => [a.id, a.name])])
  const name = (id: string) => names.get(id) ?? words(id)
  return (
    <div className="space-y-3">
      <p className="text-dim">Every role uses the default model unless you choose another one here. An agent that works with fixed rules only asks no model, so a choice for it changes nothing.</p>
      <Problem>{error ?? agents.error}</Problem>
      <ul className="divide-y divide-line/60">
        {own.map((m) => (
          <li key={m.role} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <div className="min-w-0"><p className="font-medium">{name(m.role)}</p><p className="break-all text-dim"><span className="font-mono text-xs">{m.model}</span> on {providers.find((p) => p.id === m.provider_id)?.name ?? 'an unknown provider'}</p></div>
            <div className="flex gap-2">
              <button type="button" className="btn" aria-label={`Change model for ${name(m.role)}`} onClick={() => setRole(m.role)}>Change</button>
              <button type="button" className="btn" disabled={busy} aria-label={`Use the default model for ${name(m.role)}`}
                onClick={() => run(async () => { await call(`/models/${m.role}`, 'DELETE'); setRole(''); await changed() })}>Use the default</button>
            </div>
          </li>
        ))}
      </ul>
      <Field label="Choose a model for one role"><select value={role} onChange={(e) => setRole(e.target.value)}>
        <option value="">No role chosen</option>
        {[...new Set([...names.keys(), ...own.map((m) => m.role)])].map((id) => <option key={id} value={id}>{name(id)}</option>)}</select></Field>
      {role && <ModelForm key={role} role={role} label={name(role)} providers={providers} current={own.find((m) => m.role === role)} changed={changed} />}
    </div>
  )
}

type VoiceStatus = { ready: boolean; engine: boolean; model: boolean; folder: string; help: string; max_seconds: number; speaks: boolean; speaker: string }

function Voice() {
  const { data, error, reload } = useLoad<VoiceStatus>('/voice/status')
  return (
    <Panel title="Voice" action={<button type="button" className="btn" onClick={reload}>Look again</button>}>
      <Problem>{error}</Problem>
      {!data && !error && <Loading what="Checking the voice programs" />}
      {data && (
        <div className="space-y-3">
          <p className="text-dim">Recordings are turned into text on this computer and are not kept. KokoroTTS reads answers aloud, also on this computer.</p>
          <Facts rows={[
            ['Speech to text', <Badge tone={data.ready ? 'good' : 'warn'} open={!data.ready}>{data.ready ? 'Ready' : 'Not ready'}</Badge>],
            ['Speech model folder', <span className="break-all font-mono text-xs">{data.folder}</span>],
            ['Longest recording', `${data.max_seconds} seconds`],
            ['KokoroTTS', <Badge tone={data.speaks ? 'good' : 'warn'} open={!data.speaks}>{data.speaks ? 'Reached' : 'Not reached'}</Badge>],
            ['Voice name', <span className="font-mono text-xs">{data.speaker}</span>],
          ]} />
          {data.help && <p className="break-words"><span className="font-medium">To use speech to text: </span>{data.help}</p>}
          {!data.speaks && <p>Start KokoroTTS on this computer to hear answers. Without it, answers are text only.</p>}
        </div>
      )}
    </Panel>
  )
}

const Safety = () => (
  <Panel title="Safety" action={<a className="link" href="#/safety">Open the safety center</a>}>
    <div className="space-y-4">
      <p className="text-dim">These rules are part of Dagsmith. No setting changes them.</p>
      <List title="Always needs your approval in the safety center" items={['Loading firmware onto a board', 'Listening to a board, because opening the port can restart it']} />
      <List title="Needs your decision in the project" items={['A new circuit, before the work that builds on it can start']} />
      <List title="Always refused" items={['Power control', 'Other high risk operations']} />
      <p>An approval covers exact files, one port and one board. It works once and ends after 10 minutes. The assistant and the agents cannot give it.</p>
    </div>
  </Panel>
)

function SystemFacts() {
  const { data, error } = useLoad<Overview>('/overview')
  return (
    <Panel title="This computer and AI use">
      <Problem>{error}</Problem>
      {!data && !error && <Loading what="Loading system facts" />}
      {data && (
        <div className="grid gap-x-8 md:grid-cols-2">
          <Facts rows={[['System', data.system.os], ['Python', data.system.python], ['Free disk space', `${data.system.disk_free_gb} GB`]]} />
          <Facts rows={[
            ['Calls to AI models', data.ai_usage.calls.toLocaleString()],
            ['Tokens sent and received', `${data.ai_usage.tokens_in.toLocaleString()} and ${data.ai_usage.tokens_out.toLocaleString()}`],
            ['Cost', data.ai_usage.cost_usd === null ? 'Not known, no call had a price' : `${data.ai_usage.cost_usd.toFixed(4)} USD${data.ai_usage.calls_without_price ? `, without ${data.ai_usage.calls_without_price} calls that had no price` : ''}`],
          ]} />
        </div>
      )}
    </Panel>
  )
}

function Tools() {
  const caps = useLoad<Capability[]>('/capabilities')
  const [fresh, setFresh] = useState<Capability[]>()
  const { busy, error, run } = useAction()
  const list = fresh ?? caps.data
  return (
    <Panel title="Engineering tools on this computer" action={
      <button type="button" className="btn" disabled={busy || !list} onClick={() => run(async () => setFresh(await call('/capabilities?refresh=true')))}>{busy ? 'Checking…' : 'Check again'}</button>}>
      <Problem>{error ?? caps.error}</Problem>
      {!list && !caps.error && <Loading what="Checking installed tools" />}
      {list && (
        <div className="overflow-x-auto" role="group" aria-label="Tools table" tabIndex={0}>
          <table className="w-full min-w-[40rem] text-left">
            <thead className="text-dim"><tr>{['Tool', 'Used for', 'Status', 'How to add it'].map((h) => <th key={h} scope="col" className="py-2 pr-4 font-medium">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-line">
              {list.map((c) => (
                <tr key={c.id} className="align-top">
                  <th scope="row" title={c.path || undefined} className="py-2 pr-4 font-medium">{c.name}</th><td className="py-2 pr-4 text-dim">{c.purpose}</td>
                  <td className="py-2 pr-4">{c.status === 'available' ? <Badge tone="good">{`Ready ${c.version}`}</Badge> : c.status === 'missing' ? <Badge tone="dim" open>Not installed</Badge> : <Badge tone="bad">Found, but not working</Badge>}</td>
                  <td className="break-words py-2 text-dim">{c.help}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}

function Backups() {
  const list = useLoad<{ folder: string; files: { name: string; bytes: number }[] }>('/backups')
  const { busy, error, run } = useAction()
  return (
    <Panel title="Storage and backups" action={
      <button type="button" className="btn" disabled={busy} onClick={() => run(async () => { await call('/backups', 'POST'); await list.reload() })}>{busy ? 'Backing up…' : 'Back up now'}</button>}>
      <Problem>{error ?? list.error}</Problem>
      <p className="text-dim">Holds your projects, library and settings, but no API keys. Copy it to another disk: a backup on this disk is lost with it.</p>
      {list.data && <p className="mt-2 break-all font-mono text-xs text-dim">{list.data.folder}</p>}
      {!list.data && !list.error && <Loading what="Loading backups" />}
      {list.data && !list.data.files.length && <div className="mt-3"><Empty>No backup yet.</Empty></div>}
      <ul className="mt-2 divide-y divide-line/60">{list.data?.files.slice(0, 5).map((f) => <li key={f.name} className="flex justify-between gap-4 py-1.5"><span className="break-all font-mono text-xs leading-5">{f.name}</span><span className="shrink-0 text-dim">{(f.bytes / 1e6).toFixed(1)} MB</span></li>)}</ul>
      {list.data && list.data.files.length > 5 && <p className="text-dim">And {list.data.files.length - 5} older in the folder.</p>}
    </Panel>
  )
}

export function Settings() {
  const providers = useLoad<Provider[]>('/providers')
  const models = useLoad<ModelConfig[]>('/models')
  const settings = useLoad<AppSettings>('/settings')
  const name = useAction()
  const [nameSaved, setNameSaved] = useState(false)
  const base = useId()
  const modelsOf = (form: (p: Provider[], m: ModelConfig[]) => ReactNode) => providers.data && models.data
    ? providers.data.length ? form(providers.data, models.data) : <Empty>Add a provider first.</Empty>
    : !providers.error && !models.error && <Loading what="Loading models" />
  const sections: [string, ReactNode][] = [
    ['General', (
      <Panel title="General">
        {!settings.data && !settings.error && <Loading what="Loading your name" lines={1} />}
        {settings.data && (
          <form className="max-w-md" onChange={() => setNameSaved(false)} onSubmit={name.submit(async (f) => { await call('/settings', 'PUT', f); setNameSaved(true) })}>
            <Field label="Your name" hint="Shown on the command center"><input name="operator_name" maxLength={80} defaultValue={settings.data.operator_name} /></Field>
            <button className="btn mt-3" disabled={name.busy}>{nameSaved ? 'Saved' : 'Save'}</button>
          </form>
        )}
        <Problem>{name.error}</Problem>
      </Panel>)],
    ['AI providers', (
      <Panel title="AI providers">
        <p className="text-dim">What you write to an agent or the assistant goes to the provider of its model. A saved key is never shown again.</p>
        {!providers.data && !providers.error && <Loading what="Loading providers" />}
        {providers.data?.length === 0 && <div className="mt-3"><Empty>No provider yet. Add one, so the agents can ask a model.</Empty></div>}
        <ul className="divide-y divide-line">{providers.data?.map((p) => <ProviderRow key={p.id} p={p} changed={providers.reload} />)}</ul>
        <AddProvider changed={providers.reload} />
      </Panel>)],
    ['Models', (
      <div className="grid items-start gap-5 2xl:grid-cols-2">
        <Panel title="Default model">{modelsOf((p, m) => <ModelForm role="default" providers={p} current={m.find((x) => x.role === 'default')} changed={models.reload} />)}</Panel>
        <Panel title="Models for single roles">{modelsOf((p, m) => <RoleModels providers={p} configs={m} changed={models.reload} />)}</Panel>
      </div>)],
    ['Voice', <Voice />],
    ['Safety', <Safety />],
    ['Storage and backups', <Backups />],
    ['Diagnostics', <div className="space-y-5"><Tools /><SystemFacts /></div>],
  ]
  return (
    <Page title="Settings">
      <Problem retry={() => { void providers.reload(); void models.reload(); void settings.reload() }}>{providers.error ?? models.error ?? settings.error}</Problem>
      <div className="grid gap-5 lg:grid-cols-[11rem_minmax(0,1fr)]">
        <nav aria-label="Settings sections" className="flex flex-wrap gap-1 self-start lg:sticky lg:top-0 lg:flex-col">
          {sections.map(([title], i) => <button key={title} type="button" className="btn-quiet justify-start" onClick={() => { const to = document.getElementById(`${base}-${i}`); to?.scrollIntoView(); to?.focus({ preventScroll: true }) }}>{title}</button>)}
        </nav>
        <div className="min-w-0 max-w-6xl space-y-5">
          {sections.map(([title, content], i) => <div key={title} id={`${base}-${i}`} tabIndex={-1} role="group" aria-label={title} className="scroll-mt-4 outline-none">{content}</div>)}
        </div>
      </div>
    </Page>
  )
}
