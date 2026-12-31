import { useEffect, type ReactNode } from 'react'
import { useLoad, useOnChange, type ModelConfig, type Provider } from '../api'
import { Badge } from '../ui'
import { setMotion, useStill } from '../motion'
import { isActive, useWork } from '../work'

/** Where a request really goes. A local address can still belong to a gateway that passes text on. */
export function reach(p: Provider): string {
  const local = ['127.0.0.1', 'localhost', '[::1]'].includes(new URL(p.base_url).hostname)
  return !local ? 'Cloud' : p.kind === 'ollama' ? 'On this computer' : 'Local gateway, may use the cloud'
}

const Item = ({ label, children }: { label: string; children: ReactNode }) => (
  <div className="flex min-w-0 items-baseline gap-1.5"><dt className="label">{label}</dt><dd className="min-w-0 truncate">{children}</dd></div>
)

/** Settings sends this window event after it changed a provider or a model. */
export const MODELS_CHANGED = 'dagsmith-models-changed'

export function StatusBar({ page }: { page: string }) {
  const { projects, hardware, online, error } = useWork()
  const models = useLoad<ModelConfig[]>('/models')
  const providers = useLoad<Provider[]>('/providers')
  const still = useStill()
  const look = () => { void models.reload(); void providers.reload() }
  useOnChange(`${page} ${online}`, look)
  useEffect(() => {
    addEventListener(MODELS_CHANGED, look)
    return () => removeEventListener(MODELS_CHANGED, look)
  }, [models.reload, providers.reload])

  const model = models.data?.find((m) => m.role === 'default')
  const provider = providers.data?.find((p) => p.id === model?.provider_id)
  const running = projects?.flatMap((p) => p.tasks).filter((t) => t.status === 'running').length ?? 0
  const waiting = projects?.flatMap((p) => p.tasks).filter((t) => isActive(t.status)).length ?? 0
  const decide = (projects?.flatMap((p) => p.results).filter((r) => r.needs_decision).length ?? 0) + hardware.length
  const first = projects?.find((p) => p.results.some((r) => r.needs_decision))
  // The same troubles that the command center lists, so the two never disagree.
  const trouble = projects?.some((p) => p.tasks.some((t) => t.status === 'failed' || t.status === 'blocked')
    || p.results.filter((r) => r.type === 'AuditReport').sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))[0]?.state === 'problems_found')

  return (<>
    <dl aria-label="System status" className="flex min-w-0 flex-1 flex-wrap items-center gap-x-5 gap-y-1 text-xs">
      <Item label="System">{!online ? <Badge tone="bad">Not connected</Badge> : error ? <Badge tone="warn">{error}</Badge> : !projects ? <Badge tone="dim" open>Connecting</Badge>
        : waiting ? <Badge tone="accent" live>Working</Badge> : <Badge tone="good">Ready</Badge>}</Item>
      <Item label="Running tasks"><span className="font-mono">{projects ? running : '–'}</span></Item>
      <Item label="Waiting for you">{!projects ? '–' : decide ? <a className="font-medium text-warn underline" href={first ? `#/projects/${first.id}` : '#/safety'}>{decide} {decide === 1 ? 'decision' : 'decisions'}</a>
        : trouble ? <a className="font-medium text-warn underline" href="#/">Problems to look at</a> : 'Nothing'}</Item>
      <Item label="AI model">{!models.data ? '–' : model ? <span className="font-mono" title={provider && `${provider.name}: ${reach(provider)}`}>{model.model}</span> : <a className="text-warn underline" href="#/settings">Choose a model</a>}</Item>
      {provider && <Item label="Runs">{reach(provider)}</Item>}
    </dl>
    <button type="button" className="btn-quiet shrink-0 text-xs" aria-pressed={!still} title="Moving pictures and effects" onClick={() => setMotion(still)}>
      <span aria-hidden className={`size-2 rounded-full border border-current ${still ? '' : 'bg-ember text-ember'}`} />Motion {still ? 'off' : 'on'}</button>
  </>)
}
