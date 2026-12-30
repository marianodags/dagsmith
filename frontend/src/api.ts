import { useCallback, useEffect, useRef, useState } from 'react'
import type { Concepts, Documents, Software, Systems } from './pages/DesignViews'
import type { Calculation, Diagnosis, Procurement } from './pages/DisciplineViews'
import type { Simulation } from './pages/SimulationViews'

export const STATUSES = ['IDEA', 'RESEARCHING', 'FEASIBILITY_REVIEW', 'PLANNING', 'DESIGNING', 'IMPLEMENTING', 'SIMULATING',
  'TESTING', 'AWAITING_APPROVAL', 'REVISING', 'COMPLETED', 'BLOCKED', 'ARCHIVED'] as const
export type Status = (typeof STATUSES)[number]

export type Project = {
  id: string; name: string; description: string; status: Status; disciplines: string[]
  folder: string; created_at: string; updated_at: string
}
export type Provider = { id: string; name: string; kind: string; base_url: string; key_source: 'keychain' | 'environment' | 'none' }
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
export type Completion = { text: string; provider: string; model: string; tokens_in: number; tokens_out: number; used_fallback: boolean }

export const TOKEN = 'dagsmith-token'

/** The start link carries the token after "#". Keep it, then take it out of the address bar. */
export function takeToken() {
  const found = /^#token=(.+)$/.exec(location.hash)
  if (!found) return
  localStorage.setItem(TOKEN, decodeURIComponent(found[1]))
  history.replaceState(null, '', '#/')
}

export async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let r: Response
  try {
    r = await fetch(`/api${path}`, {
      method,
      headers: { Authorization: `Bearer ${localStorage.getItem(TOKEN) ?? ''}`, 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new Error('Dagsmith is not running. Start it, then reload this page.')
  }
  const data = r.status === 204 ? undefined : await r.json().catch(() => undefined)
  if (r.ok) return data as T
  const detail = data?.detail
  throw new Error(Array.isArray(detail) ? detail.map((d) => d.msg.replace('Value error, ', '')).join('. ') : (detail ?? `Dagsmith answered with error ${r.status}`))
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

export type TaskStatus = 'pending' | 'running' | 'succeeded' | 'failed' | 'blocked' | 'cancelled'
export type Task = {
  id: string; key: string; agent: string; title: string; description: string; acceptance: string
  status: TaskStatus; attempts: number; note: string; needs: string[]; started_at: string | null; finished_at: string | null
}
/** A result without its content, from `/work`. The content is in `/projects/<id>/artifacts`. */
export type Result = { id: string; task_id: string; type: Artifact['type']; version: number; author: string; state: string; created_at: string; needs_decision: boolean }
export type ProjectWork = { id: string; name: string; status: Status; updated_at: string; tasks: Task[]; results: Result[] }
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
  limits: { dry_percent: number; wet_percent: number; max_run_seconds: number; rest_minutes: number; max_daily_seconds?: number; why: string }
  build: { tool: string; seconds: number; ram: [number, number] | null; flash: [number, number] | null; binary: string; binary_bytes: number; binary_sha256: string }
}
/** One line you reported at the bench. `item` counts into `bench_tests`. */
export type BenchReport = { item: number; result: 'passed' | 'failed'; value?: number | null; unit?: string; note: string; at: string }
export type Tests = { logic_tests: { name: string; passed: boolean }[]; bench_tests: { do: string; expect: string; result: string }[]; not_tested: string[] }
export type Audit = { checks: Check[]; requirements: { id: string; text: string; verdict: string; reason: string; source?: string; quote?: string }[]; calculations_failed?: string[]; concerns: string[]; conclusion: string }
export type Artifact = {
  id: string; task_id: string; version: number; author: string; model: string; state: string; created_at: string
  made_with?: { inputs: Record<string, number>; tools: { what: string; tool: string; outcome: string }[] } | null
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
  | { type: 'SimulationReport'; content: Simulation }
  | { type: 'DocumentSet'; content: Documents }
  | { type: 'ProcurementList'; content: Procurement }
  | { type: 'DiagnosisReport'; content: Diagnosis }
  | { type: `${'Electrical' | 'Mechanical' | 'Robotics' | 'Vision' | 'Civil' | 'Chemical' | 'Vehicle' | 'Energy'}Calculation`; content: Calculation })
