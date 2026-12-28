import { useState } from 'react'
import { call, useLoad, type Capability, type Completion, type ModelConfig, type Provider, type Settings as AppSettings } from '../api'
import { Field, Panel, Problem, useAction } from '../ui'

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
  const saveKey = submit(async (form) => { await call(`/providers/${p.id}`, 'PATCH', { api_key: form.api_key }); await changed() })
  return (
    <li className="space-y-2 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0"><p className="font-medium">{p.name}</p><p className="break-all text-dim">{p.base_url}</p><p className="text-dim">{KEY[p.key_source]}</p></div>
        <button className="btn" disabled={busy} aria-label={`Remove ${p.name}`}
          onClick={() => confirm(`Remove ${p.name} and its saved key?`) && run(async () => { await call(`/providers/${p.id}`, 'DELETE'); await changed() })}>Remove</button>
      </div>
      {p.kind === 'ollama' && <p className={p.key_source === 'none' ? 'text-dim' : 'text-warn'}>
        {p.key_source === 'none' ? 'Ollama needs no key.' : 'Ollama needs no key. Leave the box empty and press Save key to remove this one.'}</p>}
      {(p.kind !== 'ollama' || p.key_source !== 'none') && <form key={p.key_source} onSubmit={saveKey} className="flex gap-2">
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
  const add = submit(async (form) => { await call('/providers', 'POST', { ...form, kind, api_key: form.api_key || null }); await changed() })
  return (
    <details className="mt-3 border-t border-line pt-3">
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

function DefaultModel({ providers, current }: { providers: Provider[]; current?: ModelConfig }) {
  const [providerId, setProviderId] = useState(current?.provider_id ?? providers[0]?.id)
  const [saved, setSaved] = useState(!!current)
  const [result, setResult] = useState<Completion>()
  const models = useLoad<string[]>(`/providers/${providerId}/models`)
  const { busy, error, run, submit } = useAction()
  const price = (v: string) => (v === '' ? null : Number(v))
  const save = submit(async (f) => {
    await call('/models/default', 'PUT', { provider_id: providerId, model: f.model, price_in: price(f.price_in), price_out: price(f.price_out) })
    setSaved(true)
    setResult(undefined)
  })
  return (
    <form onSubmit={save} onChange={() => setSaved(false)} className="space-y-3">
      <Field label="Provider"><select value={providerId} onChange={(e) => setProviderId(e.target.value)}>
        {providers.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
      <Field label="Model" hint={models.error ? `Could not list models: ${models.error}` : models.data ? `${models.data.length} models found` : 'Looking for models…'}>
        <input name="model" list="models" required maxLength={160} defaultValue={current?.model} /></Field>
      <datalist id="models">{models.data?.map((m) => <option key={m} value={m} />)}</datalist>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Input price" hint="USD per million tokens, optional"><input name="price_in" type="number" min="0" step="any" defaultValue={current?.price_in ?? ''} /></Field>
        <Field label="Output price" hint="USD per million tokens, optional"><input name="price_out" type="number" min="0" step="any" defaultValue={current?.price_out ?? ''} /></Field>
      </div>
      <Problem>{error}</Problem>
      <div className="flex gap-2">
        <button className="btn-main" disabled={busy}>Save model</button>
        <button type="button" className="btn" disabled={busy || !saved} onClick={() => run(async () => { setResult(undefined); setResult(await call<Completion>('/models/default/test', 'POST')) })}>
          {busy ? 'Working…' : 'Test model'}</button>
      </div>
      {result && <p role="status" className="text-good">{result.model} answered: {result.text.slice(0, 200) || '(empty answer)'}</p>}
    </form>
  )
}

function Tools() {
  const caps = useLoad<Capability[]>('/capabilities')
  const [fresh, setFresh] = useState<Capability[]>()
  const { busy, error, run } = useAction()
  const list = fresh ?? caps.data
  const tone = { available: 'text-good', missing: 'text-dim', error: 'text-bad' }
  return (
    <Panel title="Engineering tools on this computer" action={
      <button className="btn" disabled={busy || !list} onClick={() => run(async () => setFresh(await call('/capabilities?refresh=true')))}>{busy ? 'Checking…' : 'Check again'}</button>}>
      <Problem>{error ?? caps.error}</Problem>
      {!list && !caps.error && <p className="text-dim">Checking installed tools…</p>}
      {list && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[40rem] text-left">
            <thead className="text-dim"><tr>{['Tool', 'Used for', 'Status', 'How to add it'].map((h) => <th key={h} className="py-2 pr-4 font-medium">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-line">
              {list.map((c) => (
                <tr key={c.id} className="align-top">
                  <th scope="row" className="py-2 pr-4 font-medium">{c.name}</th><td className="py-2 pr-4 text-dim">{c.purpose}</td>
                  <td className={`py-2 pr-4 ${tone[c.status]}`}>{c.status === 'available' ? `Ready ${c.version}` : c.status === 'missing' ? 'Not installed' : 'Found, but not working'}</td>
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
    <Panel title="Backup" action={
      <button className="btn" disabled={busy} onClick={() => run(async () => { await call('/backups', 'POST'); await list.reload() })}>{busy ? 'Backing up…' : 'Back up now'}</button>}>
      <Problem>{error ?? list.error}</Problem>
      <p className="text-dim">Holds your projects, library and settings, but no API keys. Copy it to another disk: a backup on this disk is lost with it.</p>
      {list.data && <p className="mt-2 break-all font-mono text-dim">{list.data.folder}</p>}
      <ul className="mt-2">{list.data?.files.slice(0, 5).map((f) => <li key={f.name}>{f.name} <span className="text-dim">{(f.bytes / 1e6).toFixed(1)} MB</span></li>)}</ul>
    </Panel>
  )
}

export function Settings() {
  const providers = useLoad<Provider[]>('/providers')
  const models = useLoad<ModelConfig[]>('/models')
  const settings = useLoad<AppSettings>('/settings')
  const name = useAction()
  const [nameSaved, setNameSaved] = useState(false)
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Settings</h1>
      <Problem>{providers.error ?? models.error ?? settings.error}</Problem>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Panel title="AI providers">
          <ul className="divide-y divide-line">{providers.data?.map((p) => <ProviderRow key={p.id} p={p} changed={providers.reload} />)}</ul>
          <AddProvider changed={providers.reload} />
        </Panel>
        <div className="space-y-6">
          <Panel title="Default model">
            {providers.data && models.data && (providers.data.length
              ? <DefaultModel providers={providers.data} current={models.data.find((m) => m.role === 'default')} />
              : <p className="text-dim">Add a provider first.</p>)}
          </Panel>
          <Panel title="Your name">
            {settings.data && (
              <form className="flex gap-2" onChange={() => setNameSaved(false)} onSubmit={name.submit(async (f) => { await call('/settings', 'PUT', f); setNameSaved(true) })}>
                <input name="operator_name" aria-label="Your name" maxLength={80} defaultValue={settings.data.operator_name} />
                <button className="btn shrink-0" disabled={name.busy}>{nameSaved ? 'Saved' : 'Save'}</button>
              </form>
            )}
            <Problem>{name.error}</Problem>
          </Panel>
        </div>
      </div>
      <Backups />
      <Tools />
    </div>
  )
}
