/** How a project is delivered. Engineering keeps the existing workflow; software adds SDLC stages. */
export const LIFECYCLES = [
  { value: 'engineering', label: 'Engineering', hint: 'Circuits, firmware, mechanics and physical builds. Uses the existing engineering workflow.' },
  { value: 'software', label: 'Software', hint: 'An app, service, API or tool delivered as code.' },
  { value: 'hybrid', label: 'Hybrid', hint: 'Software plus hardware or firmware in one project.' },
] as const

export type LifecycleType = (typeof LIFECYCLES)[number]['value']

/** The 13 software project types from the SDLC design. */
export const SOFTWARE_TYPES = [
  { value: 'web_app', label: 'Web app' },
  { value: 'mobile_app', label: 'Mobile app' },
  { value: 'desktop_app', label: 'Desktop app' },
  { value: 'backend', label: 'Backend service' },
  { value: 'rest_api', label: 'REST API' },
  { value: 'graphql_api', label: 'GraphQL API' },
  { value: 'saas', label: 'SaaS' },
  { value: 'enterprise', label: 'Enterprise system' },
  { value: 'developer_tools', label: 'Developer tools' },
  { value: 'ai_apps', label: 'AI applications' },
  { value: 'automation', label: 'Automation' },
  { value: 'full_stack', label: 'Full-stack' },
  { value: 'open_source', label: 'Open source' },
] as const

export type SoftwareProjectType = (typeof SOFTWARE_TYPES)[number]['value']

export const lifecycleLabel = (value: string | undefined): string =>
  LIFECYCLES.find((x) => x.value === value)?.label ?? 'Engineering'

export const softwareTypeLabel = (value: string | null | undefined): string =>
  SOFTWARE_TYPES.find((x) => x.value === value)?.label ?? ''

/** One line for lists: "Hybrid, Web app" or "Engineering". */
export function kindOfProject(p: { lifecycle_type?: string; project_type?: string | null }): string {
  const lifecycle = lifecycleLabel(p.lifecycle_type)
  const software = softwareTypeLabel(p.project_type)
  return software ? `${lifecycle}, ${software}` : lifecycle
}
