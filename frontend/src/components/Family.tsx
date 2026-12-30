/** The color and picture of each agent. The color says the kind of work, and the text next to it says the same. */
const FAMILY = {
  think: ['command', 'intent_engine', 'planner', 'invention_architect', 'systems_engineer'],
  power: ['electronics', 'electronics_engineer', 'electrical_engineer', 'energy_engineer', 'procurement'],
  code: ['testing', 'embedded_engineer', 'software_engineer', 'vision_engineer', 'debugging_engineer'],
  matter: ['agents', 'mechanical_engineer', 'robotics_engineer', 'civil_engineer', 'chemical_engineer', 'vehicle_engineer'],
  proof: ['projects', 'scientific_research', 'simulation_engineer', 'test_engineer', 'independent_auditor', 'documentation_engineer'],
}
const familyOf = (agent: string) => (Object.keys(FAMILY) as (keyof typeof FAMILY)[]).find((f) => FAMILY[f].includes(agent)) ?? 'think'
/** The name of a color in index.css. */
export const familyHue = (agent: string) => `--hue-${FAMILY[familyOf(agent)][0]}`
export const familyColor = (agent: string) => `var(${familyHue(agent)})`

const PICTURE: Record<string, string> = {
  intent_engine: 'M12 4a6 6 0 0 0-3 11v2h6v-2a6 6 0 0 0-3-11zM10 20h4',
  planner: 'M5 5h5v4H5zM14 10h5v4h-5zM5 15h5v4H5zM10 7h3v5h1M10 17h3v-5',
  invention_architect: 'M12 3l2.5 6.500L21 12l-6.5 2.500L12 21l-2.5-6.500L3 12l6.5-2.500z',
  systems_engineer: 'M12 9a3 3 0 1 0 0 6a3 3 0 0 0 0-6zM12 3v6M12 15v6M3 12h6M15 12h6',
  scientific_research: 'M10 4a6 6 0 1 0 0 12a6 6 0 0 0 0-12zM15 15l5 5M8 10h4',
  electronics_engineer: 'M3 12h3l1.5-4l3 8l3-8l3 8l1.5-4h3',
  electrical_engineer: 'M13 3L5 14h6l-1 7l8-11h-6z',
  energy_engineer: 'M4 8h13v8H4zM17 10.500h3v3h-3M7 10.500v3M10 10.500v3',
  procurement: 'M3 5h3l2 10h10l2-7H7M9 19h1M16 19h1',
  embedded_engineer: 'M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4',
  software_engineer: 'M8 7l-5 5l5 5M16 7l5 5l-5 5M14 4l-4 16',
  vision_engineer: 'M2 12s4-6 10-6s10 6 10 6s-4 6-10 6s-10-6-10-6zM12 9.500a2.5 2.5 0 1 0 0 5a2.5 2.5 0 0 0 0-5z',
  debugging_engineer: 'M8 9h8v6a4 4 0 0 1-8 0zM9 9a3 3 0 0 1 6 0M12 9v10M4 8l4 3M20 8l-4 3M3 14h5M16 14h5M5 20l3-3M19 20l-3-3',
  mechanical_engineer: 'M12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8zM12 2v4M12 18v4M2 12h4M18 12h4M5 5l2.8 2.800M16.2 16.200L19 19M19 5l-2.8 2.800M7.8 16.200L5 19',
  robotics_engineer: 'M5 20h8M9 20v-5l-3-5l7-5M13 5l5 3M18 8l3-1M18 8l1 3M7 10h.1',
  civil_engineer: 'M2 17h20M4 17V9M20 17V9M4 9c4 6 12 6 16 0M8 17v-4.500M12 17v-3.500M16 17v-4.5',
  chemical_engineer: 'M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3M8 15h8',
  vehicle_engineer: 'M3 15v-3l3-1l2-4h8l2 4l3 1v3zM7 15a2 2 0 1 0 .1 0M17 15a2 2 0 1 0 .1 0',
  simulation_engineer: 'M4 4v16h16M7 15c2-8 4-8 6-3s4 3 6-5',
  test_engineer: 'M5 4h14v16H5zM8 9l1.5 1.500L12 8M8 15l1.5 1.500L12 14M14 10h2M14 16h2',
  independent_auditor: 'M12 3l8 3v6c0 5-3.5 8-8 9c-4.5-1-8-4-8-9V6zM9 12l2 2l4-4',
  documentation_engineer: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6',
}
export const AgentIcon = ({ agent, className = 'size-4', plain = false }: { agent: string; className?: string; plain?: boolean }) => (
  <svg aria-hidden viewBox="0 0 24 24" className={`shrink-0 ${className}`} fill="none" stroke={plain ? "currentColor" : familyColor(agent)} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><path d={PICTURE[agent] ?? PICTURE.systems_engineer} /></svg>
)

/** Six small bars. The level is always written next to it. */
export const Meter = ({ level, of = 6 }: { level: number; of?: number }) => (
  <span aria-hidden className="inline-flex gap-0.5">{Array.from({ length: of }, (_, i) => <span key={i} className={`h-1.5 w-4 -skew-x-12 rounded-[1px] ${i < level ? 'bg-accent' : 'bg-line'}`} />)}</span>
)
