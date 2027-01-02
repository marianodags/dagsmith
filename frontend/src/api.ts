import { useCallback, useEffect, useRef, useState } from 'react'
import type { Concepts, Documents, Software, Systems } from './pages/DesignViews'
import type { Calculation, Diagnosis, Procurement } from './pages/DisciplineViews'
import type { Simulation, SorterSimulation } from './pages/SimulationViews'

export const STATUSES = ['IDEA', 'RESEARCHING', 'FEASIBILITY_REVIEW', 'PLANNING', 'DESIGNING', 'IMPLEMENTING', 'SIMULATING',
  'TESTING', 'AWAITING_APPROVAL', 'REVISING', 'COMPLETED', 'BLOCKED', 'ARCHIVED'] as const
export type Status = (typeof STATUSES)[number]

export type Project = {
  id: string; name: string; description: string; status: Status; disciplines: string[]
  lifecycle_type?: import('./lifecycle').LifecycleType; project_type?: import('./lifecycle').SoftwareProjectType | null
  folder: string; created_at: string; updated_at: string
}
export type Provider = { id: string; name: string; kind: string; base_url: string; key_source: 'keychain' | 'environment' | 'none'; auto_pick?: boolean }
export type ProviderUse = { calls: number; success: number | null; tokens_in: number; tokens_out: number }
export type ModelState = {
  model: string; name: string; context: number | null; listed: boolean | null; status: 'ok' | 'resting' | 'failing' | 'unknown'
  rest_until: string | null; last_ok: string | null; last_fail: string | null; kind: string; error: string
}
export type ProviderHealth = Provider & {
  auto_pick: boolean; reachable: boolean | null; key_refused: boolean; listed: number; usable: number; resting: number; checked_at: string | null
  last_error: { at: string; model: string; kind: string; error: string } | null
  day: ProviderUse; week: ProviderUse; models: ModelState[]
}
export type ModelConfig = {
  role: string; provider_id: string; model: string; timeout_s: number; max_retries: number
  price_in: number | null; price_out: number | null
}
export type Capability = {
  id: string; name: string; area: string; purpose: string; status: 'available' | 'missing' | 'error'
  version: string; path: string; help: string
  note?: string; test?: string // where it comes from, and what its self-test does. No `test`: there is none
}
export type LogEvent = {
  id: number; at: string; action: string; safety_class: string; outcome: string; detail: string; project_id: string | null
}
export type Overview = {
  projects: Partial<Record<Status, number>>
  system: { os: string; python: string; disk_free_gb: number }
  default_model: string | null
  ai_usage: { calls: number; tokens_in: number; tokens_out: number; cost_usd: number | null; calls_without_price: number }
}
export type Settings = { operator_name: string }
export type Completion = { text: string; provider: string; model: string; tokens_in: number; tokens_out: number; used_fallback: boolean; answered?: string }

export const TOKEN = 'dagsmith-token'

/** Test a start-link token before replacing the one already saved on this computer. */
export async function takeToken() {
  const found = /^#token=([\w-]+)$/.exec(location.hash)
  if (!found) return
  try {
    // A stalled API must not keep the React application from starting forever.
    const response = await fetch('/api/overview', {
      headers: { Authorization: `Bearer ${found[1]}` },
      signal: AbortSignal.timeout(5000),
    })
    if (response.ok) localStorage.setItem(TOKEN, found[1])
    else if (response.status !== 401) return // not a refusal: keep the old token and the link to retry
  } catch {
    // The server may not be ready yet. Keep the old token and leave the link available to retry.
    return
  }
  history.replaceState(null, '', `${location.pathname}${location.search}#/`)
}

export async function call<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
  let r: Response
  try {
    r = await fetch(`/api${path}`, {
      method, signal,
      headers: { Authorization: `Bearer ${localStorage.getItem(TOKEN) ?? ''}`, 'Content-Type': body instanceof Blob ? 'application/octet-stream' : 'application/json' },
      body: body === undefined ? undefined : body instanceof Blob ? body : JSON.stringify(body), // a file goes as it is
    })
  } catch (e) {
    if ((e as Error).name === 'TimeoutError') throw new Error('Dagsmith does not answer. What you see may be old.')
    throw new Error('Dagsmith is not running. Start it, then reload this page.')
  }
  const data = r.status === 204 ? undefined : await r.json().catch(() => undefined)
  if (r.ok) return data as T
  const detail = data?.detail
  throw new Error(Array.isArray(detail) ? detail.map((d) => d.msg.replace('Value error, ', '')).join('. ') : (detail ?? `Dagsmith answered with error ${r.status}`))
}

/** Download a protected server-generated file without exposing the API token in a URL. */
export async function downloadFile(path: string, filename: string) {
  let response: Response
  try {
    response = await fetch(`/api${path}`, { headers: { Authorization: `Bearer ${localStorage.getItem(TOKEN) ?? ''}` } })
  } catch {
    throw new Error('Dagsmith is not running. Start it, then reload this page.')
  }
  if (!response.ok) {
    const data = await response.json().catch(() => undefined)
    throw new Error(data?.detail ?? `Dagsmith answered with error ${response.status}`)
  }
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  // Let the browser begin consuming the download before releasing its blob URL.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function useLoad<T>(path: string) {
  const [state, set] = useState<{ path: string; data?: T; error?: string }>({ path })
  const last = useRef(0)
  const reload = useCallback(async () => {
    const mine = ++last.current // only the newest request may answer
    try {
      const data = await call<T>(path)
      if (mine === last.current) set({ path, data })
    } catch (e) {
      if (mine === last.current) set((s) => ({ ...(s.path === path ? s : { path }), error: (e as Error).message }))
    }
  }, [path])
  useEffect(() => void reload(), [reload])
  const { data, error } = state.path === path ? state : { path } as typeof state // never show one address's data under another
  return { data, error, reload }
}

/** Runs when `value` becomes different, not the first time. For data that must follow the shared work. */
export function useOnChange(value: string, run: () => unknown) {
  const seen = useRef(value), latest = useRef(run)
  latest.current = run
  useEffect(() => {
    if (seen.current === value) return
    seen.current = value
    void latest.current()
  }, [value])
}

/** `verified`: code found every number in the maker's own page. It is computed, never typed. */
export type PartStatus = 'verified' | 'partly' | 'unverified' | 'stale'
export type PartRating = { name: string; group: 'electrical' | 'mechanical' | 'temperature' | 'dimensions'; label: string; value: number | string; unit: string; quote: string; unit_quote: string; url: string; page: number | null; proven: boolean }
export type PartRecord = {
  id: string; manufacturer: string; mpn: string; name: string; category: 'mechanical' | 'electronics' | 'sensors' | 'actuators'; kind: string; kind_name: string
  datasheet_url: string | null; product_url: string | null; availability: { seen: string; where: string; on: string } | null; note: string; ratings: PartRating[]
  status: PartStatus; named: boolean; checked_at: string | null; record_sha256: string; in_design: boolean; needs_review: boolean
  review: { approved: boolean; reason: string; at: string; by: string; current: boolean } | null // `current` false: the record changed since
}
export type PartOption = {
  component_id: string; verdict: 'fits' | 'missing_data' | 'rejected'; reason: string; missing: string[]; status: PartStatus; room: number | null
  rows: { check: string; kind: 'min' | 'reach' | 'max' | 'same' | 'says'; need: number | null; has: number | string | null; unit: string; reserve: number; room: number | null; result: 'pass' | 'fail' | 'unknown'; why: string }[]
}
export type PartShortlist = {
  id: string; job: string; kind: string; name: string; needs_review: boolean; options: PartOption[]; order: string
  needs: { name: string; value: number | null; unit: string; why: string }[]; in_design: string[]
}
export const checkPart = (id: string) => call<PartRecord>(`/components/${id}/verify`, 'POST')
/** Your word on exactly the record that you see. */
export const reviewPart = (p: PartRecord, approved: boolean, reason: string) => call<PartRecord>(`/components/${p.id}/review`, 'POST', { record_sha256: p.record_sha256, approved, reason })

export type TaskStatus = 'pending' | 'running' | 'succeeded' | 'failed' | 'blocked' | 'cancelled'
/** Why a task failed or waits. Dagsmith tries only passing trouble again by itself. */
export type Failure = {
  kind: string; name: string; passing: boolean; advice: string; at: string; again_at?: string; tries?: number
  upstream?: string[]; build?: { ability: string; works_for: string[]; otherwise: string }
}
export type Registry = {
  levels: string[]; machines: Record<string, string>
  skills: { id: string; name: string; agent: string; operations: string[]; machines: string[]; tools: string[]; inputs: string[]; output: string; validated_by: string; maturity: number; tests: string[]; limits: string; otherwise: string }[]
  gaps: { project_id: string; project: string; task: string; title: string; agent: string; ability: string; works_for: string[]; otherwise: string }[]
}
export type Task = {
  id: string; key: string; agent: string; title: string; description: string; acceptance: string
  status: TaskStatus; attempts: number; note: string; failure?: Failure | null; needs: string[]; started_at: string | null; finished_at: string | null
}
/** A result without its content, from `/work`. The content is in `/projects/<id>/artifacts`. */
export type Result = { id: string; task_id: string; type: Artifact['type']; version: number; author: string; state: string; created_at: string; needs_decision: boolean }
export type ProjectWork = { id: string; name: string; status: Status; lifecycle_type?: Project['lifecycle_type']; project_type?: Project['project_type']; disciplines?: string[]; updated_at: string; tasks: Task[]; results: Result[] }
export type ProjectFile = { path: string; bytes: number }
export type Agent = { id: string; name: string; discipline: string; role: string; ready: boolean; phase: number
  inputs: string[]; uses: string[]; output: string; gate: boolean; tools: string[]; asks_ai: boolean; level: number | null }
/** `level` counts into `levels`. 0 is planned, 6 is physically validated. */
export type Disciplines = { levels: string[]; disciplines: { id: string; name: string; level: number; proof: string; limit: string; agents: string[] }[] }
/** The newest self-test of one tool, from `/tool-checks`. `POST /tools/<id>/check` runs one. */
export type ToolCheck = { tool: string; at: string; ok: boolean; version: string; what: string; detail: string }
export type Brief = {
  goal: string; kind: string; disciplines: string[]; constraints: string[]; assumptions: string[]; open_questions: string[]; safety: string[]
}
export type Plan = {
  summary: string; complexity: string; subsystems: string[]
  requirements: { id: string; text: string; acceptance: string }[]
  risks: { risk: string; mitigation: string }[]
  not_covered?: string[] // plans made before phase 3 do not have it
}
export type Check = { name: string; result: 'pass' | 'warn' | 'fail'; detail: string }
export type Research = {
  parts: { id: string; name: string; note: string; facts: Record<string, { meaning: string; confirmed: boolean; source: string; page: number | null; quote: string }> }[]
  sources: { id: string; url: string; error: string }[]
  not_covered: string[]
}
export type Circuit = {
  components: { ref: string; name: string; part?: string }[] // `part` names an entry of the research, empty when any maker will do
  wiring: { net: string; joins: string[] }[]
  checks: Check[]; warnings: string[]; not_covered: string[]
}
export type Firmware = {
  board: string; pins: Record<string, number>; notes: string[]
  build: { tool: string; seconds: number; ram: [number, number] | null; flash: [number, number] | null; binary: string; binary_bytes: number; binary_sha256: string }
} & (
  { family?: undefined; limits: { dry_percent: number; wet_percent: number; max_run_seconds: number; rest_minutes: number; max_daily_seconds?: number; why: string } }
  | { family: 'microfactory'; firmware_version: string; protocol: number; numbers: { name: string; value: number; unit: string; source: string }[]; fault_codes: { code: string; meaning: string; action: string }[]
    limits: { belt_speed_mm_s: number; host_silence_ms: number; questions_to_the_camera: number; sure_percent: number; supply_low_mv: number; supply_high_mv: number; why: string } }
)
/** One line you reported at the bench. `item` counts into `bench_tests`. */
export type BenchReport = { item: number; result: 'passed' | 'failed'; value?: number | null; unit?: string; note: string; at: string }
export type Tests = { logic_tests: { name: string; passed: boolean }[]; bench_tests: { do: string; expect: string; result: string }[]; not_tested: string[] }
/** One judged line of an audit. Reports from before the rules judged have only the verdict, the reason and a quote, all from a model. */
export type Judged = {
  verdict: string; reason: string; evidence?: string[]; method?: string[]; level?: string; failure?: string; reviewer?: string
  completeness?: { needed: number; found: number; missing: string[] }; confidence?: 'lowered'
}
export type Opinion = { verdict: string; reason: string; source?: string; quote?: string }
export type Evidence = { id: string; name: string; result: 'pass' | 'fail' | 'missing' | 'blocked'; detail: string; method: string; level: string; source: { artifact?: string; version?: number | null; file?: string; sha256?: string } }
export type Audit = {
  checks: Check[]; requirements: (Judged & Opinion & { id: string; text: string; acceptance?: string; ai?: Opinion })[]; calculations_failed?: string[]; concerns: string[]; conclusion: string
  safety?: (Judged & { id: string; name: string })[]; evidence?: Evidence[]; reviewer?: string; ai_review?: { done: boolean; model: string; reason: string }
}
/** What of your library the agent was shown, and the quotes that code found in it word for word. */
export type LibraryUse = { read: string[]; quotes: { document_id: string; title: string; page: number | null; quote: string; used_for: string }[]; dropped: number }
export type Artifact = {
  id: string; task_id: string; version: number; author: string; model: string; state: string; created_at: string
  made_with?: { inputs: Record<string, number>; tools: { what: string; tool: string; outcome: string }[]; library?: LibraryUse } | null
  needs_decision: boolean; decision: { approved: boolean; reason: string; at: string } | null
} & (
  | { type: 'InventionBrief'; content: Brief }
  | { type: 'EngineeringPlan'; content: Plan }
  | { type: 'ResearchReport'; content: Research }
  | { type: 'CircuitDesign'; content: Circuit }
  | { type: 'FirmwarePackage'; content: Firmware }
  | { type: 'TestReport'; content: Tests }
  | { type: 'AuditReport'; content: Audit }
  | { type: 'ConceptReport'; content: Concepts }
  | { type: 'SystemsReport'; content: Systems }
  | { type: 'SoftwarePackage'; content: Software }
  | { type: 'SimulationReport'; content: Simulation | SorterSimulation }
  | { type: 'DocumentSet'; content: Documents }
  | { type: 'ProcurementList'; content: Procurement }
  | { type: 'DiagnosisReport'; content: Diagnosis }
  | { type: `${'Electrical' | 'Mechanical' | 'Robotics' | 'Vision' | 'Civil' | 'Chemical' | 'Vehicle' | 'Energy'}Calculation`; content: Calculation })

/** One judged picture, from `/vision`. `picture` is what the rules saw, 640 x 480. Box, centre and outline are pixels on it. */
export type Look = {
  category: string; shape: string; confidence: number; shape_confidence: number; box: [number, number, number, number] | null; centre: [number, number] | null
  area: number; outline: [number, number][]; why: string; problem: string; ms: number; picture: string | null
}
/** A picture drawn by code, with what is really in it. */
export type VisionSample = Look & { kind: string; truth: string; truth_shape: string }
export type Cameras = { ffmpeg: boolean; cameras: { id: string; name: string }[]; note: string }
/** Measured now, from single answers. A class without a picture has no numbers. */
export type VisionScore = {
  set: 'tuning' | 'held_out' | 'own'; source: string; notes: string[]; pictures: number; asked_for: number; right: number; accuracy: number | null; said_unknown: number; sure: number; skipped?: string[]
  classes: { name: string; pictures: number; right: number; false_positives: number; false_negatives: number; precision: number | null; recall: number | null }[]
  confusion: Record<string, Record<string, number>>
  wrong_bin: { kind: string; truth: string; color: string; said: string; confidence: number }[]; missed: { kind: string; truth: string; said: string; why: string }[]
  shapes: { pictures: number; right: number; wrong: number; unknown: number }; ms: { median: number; p95: number } | null
}
