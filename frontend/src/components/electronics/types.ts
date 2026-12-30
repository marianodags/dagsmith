// The answers of the routes under /electronics. A part that an older or newer backend may leave out is optional, and the page says so.
export type Kind = 'op' | 'dc' | 'tran' | 'ac' | 'noise'
export type Analysis = { kind: Kind } & Record<string, unknown>
export type Measure = Record<string, unknown>
export type Signal = { name: string; unit: string; values: (number | null)[]; phase?: (number | null)[] | null }
export type Waveforms = { x: { name: string; unit: string; values: number[] }; y: Signal[]; reduced?: string | null }
export type Measurement = { name: string; value: number | null; unit: string; expected?: number | null; tolerance_percent?: number | null; result: 'pass' | 'fail' | 'info' }
export type RunStatus = 'ran' | 'failed' | 'refused' | 'timed_out'
/** One line of the history. The waveforms, the log and more come with the run itself. */
export type RunLine = {
  id: string; project_id: string | null; name: string; example: string | null; at: string; simulator: string; version: string
  status: RunStatus; detail: string; analysis: Analysis; netlist_sha256?: string; measurements?: Measurement[]; seconds?: number
}
export type Run = RunLine & { netlist: string; waveforms: Waveforms | null; family?: Family | null; warnings?: string[]; assumptions?: string[]; log?: string }
export type Tool = {
  id: string; name: string; vendor: string; group: 'spice' | 'power' | 'interactive' | 'eda'; priority: number; license: string; commercial_use: string
  os: string[]; formats_in: string[]; formats_out: string[]; dialects: string[]; analyses: string[]; models: string; netlist: string; automation: string
  cli: string; gui_automation: string; result_formats: string[]; limitations: string[]; scope: string; sources: { url: string; what: string }[]
  checked_on: string; install: string; state: number; state_proof: string; version: string; path: string; last_check: { at: string; ok: boolean; detail: string } | null
}
export type Registry = { states: string[]; tools: Tool[] }
export type Choice = { tool: string; name: string; state: number; usable_now: boolean; reasons: string[]; cautions: string[] }
export type Advice = { choices: Choice[]; alternative: string | null }
export type Part = { ref: string; kind: string; value: string; model: string; pins: Record<string, string>; line: number }
export type Parsed = {
  title: string; components: Part[]; nets: { name: string; joins: string[] }[]; ground: string | null; rails?: unknown
  models: { name: string; kind: string; text: string }[]; parameters?: unknown; analyses?: unknown; warnings: string[]; sha256: string
}
export type Example = { id: string; name: string; group: string; what: string; netlist: string; analysis: Analysis; measures: Measure[]; formula: string; assumptions: string[] }
export type Family = {
  kind: string; runs: { label: string; values?: Record<string, unknown>; measurements: Measurement[]; detail?: string }[]
  summary: { name: string; unit: string; min: number | null; max: number | null; mean: number | null }[]
}
export type Comparison = { rows: { name: string; unit: string; a: number | null; b: number | null; difference_percent: number | null }[]; same_netlist: boolean; same_simulator: boolean; notes: string[] }
export type Exported = { name: string; text: string; record: { source_format: string; destination_format: string; tool: string; version: string; warnings: string[]; unsupported: string[]; validation: string } }
