import type { IconName } from './components/Icon'

export type NavGroup = 'Work' | 'Build' | 'Assist' | 'Control'

/** Top-level routes. Order is preserved because the menu and screen readers follow it. */
export const NAV: [string, string, IconName, NavGroup][] = [
  ['', 'Command center', 'command', 'Work'],
  ['projects', 'Projects', 'projects', 'Work'],
  ['workspace', 'Workspace', 'workspace', 'Work'],
  ['electronics', 'Electronics', 'electronics', 'Build'],
  ['code', 'Code lab', 'code', 'Build'],
  ['microfactory', 'Microfactory', 'factory', 'Build'],
  ['components', 'Components', 'parts', 'Build'],
  ['testing', 'Simulation and tests', 'testing', 'Build'],
  ['agents', 'Agents', 'agents', 'Assist'],
  ['knowledge', 'Knowledge', 'knowledge', 'Assist'],
  ['academic', 'Academic', 'academic', 'Assist'],
  ['assistant', 'Talk', 'assistant', 'Assist'],
  ['safety', 'Safety', 'safety', 'Control'],
  ['settings', 'Settings', 'settings', 'Control'],
]

export const NAV_GROUPS: NavGroup[] = ['Work', 'Build', 'Assist', 'Control']
