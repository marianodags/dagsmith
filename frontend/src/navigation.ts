import type { IconName } from './components/Icon'

export type NavGroup = 'Work' | 'Engineering' | 'Research' | 'AI' | 'Control'

/** Top-level routes. Order is preserved because the menu and screen readers follow it. */
export const NAV: [string, string, IconName, NavGroup][] = [
  ['', 'Command center', 'command', 'Work'],
  ['projects', 'Projects', 'projects', 'Work'],
  ['workspace', 'Workspace', 'workspace', 'Work'],
  ['electronics', 'Electronics', 'electronics', 'Engineering'],
  ['code', 'Code lab', 'code', 'Engineering'],
  ['microfactory', 'Microfactory', 'factory', 'Engineering'],
  ['components', 'Components', 'parts', 'Engineering'],
  ['testing', 'Simulation and tests', 'testing', 'Engineering'],
  ['knowledge', 'Knowledge', 'knowledge', 'Research'],
  ['academic', 'Academic', 'academic', 'Research'],
  ['agents', 'Agents', 'agents', 'AI'],
  ['assistant', 'AI Copilot', 'assistant', 'AI'],
  ['safety', 'Safety', 'safety', 'Control'],
  ['settings', 'Settings', 'settings', 'Control'],
]

export const NAV_GROUPS: NavGroup[] = ['Work', 'Engineering', 'Research', 'AI', 'Control']
