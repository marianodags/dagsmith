/** Small line icons, drawn here so no icon library is needed. They are decoration: the text next to them says the same. */
const PATHS = {
  command: 'M3 12h4l2-6 4 12 2-6h6',
  projects: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  assistant: 'M4 5h16v11H9l-5 4zM8 9h8M8 12h5',
  agents: 'M12 3v4M6 12v-2h12v2M12 7v3M4 12h4v4H4zM10 12h4v4h-4zM16 12h4v4h-4zM6 16v4M12 16v4M18 16v4',
  workspace: 'M8 7l-5 5 5 5M16 7l5 5-5 5M14 4l-4 16',
  electronics: 'M7 7h10v10H7zM3 10h4M3 14h4M17 10h4M17 14h4M10 3v4M14 3v4M10 17v4M14 17v4',
  code: 'M4 4h16v16H4zM10 9l-3 3 3 3M14 9l3 3-3 3',
  factory: 'M3 20V10l5 3v-3l5 3V6h4l1 14zM3 20h18M7 17h2M12 17h2',
  parts: 'M4 7l8-4 8 4v10l-8 4-8-4zM4 7l8 4 8-4M12 11v10',
  testing: 'M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3M8 15h8',
  knowledge: 'M4 4h6a2 2 0 0 1 2 2v14a2 2 0 0 0-2-2H4zM20 4h-6a2 2 0 0 0-2 2v14a2 2 0 0 1 2-2h6z',
  academic: 'M2 9l10-5 10 5-10 5zM6 12v5c0 1 3 3 6 3s6-2 6-3v-5M22 9v7',
  safety: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.500-1-8-4-8-9V6zM9 12l2 2 4-4',
  settings: 'M4 7h10M18 7h2M4 17h2M10 17h10M14 5v4M8 15v4',
  menu: 'M4 6h16M4 12h16M4 18h16',
  close: 'M6 6l12 12M18 6L6 18',
  left: 'M14 6l-6 6 6 6',
  right: 'M10 6l6 6-6 6',
  copy: 'M9 9h11v11H9zM5 15H4V4h11v1',
  download: 'M12 4v11M7 11l5 5 5-5M5 20h14',
  mic: 'M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5 11a7 7 0 0 0 14 0M12 18v3',
  speaker: 'M4 9v6h4l5 4V5L8 9zM17 9a4 4 0 0 1 0 6',
  stop: 'M6 6h12v12H6z',
  search: 'M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5L21 21',
} as const
export type IconName = keyof typeof PATHS

export const Icon = ({ name, className = 'size-4' }: { name: IconName; className?: string }) => (
  <svg aria-hidden viewBox="0 0 24 24" className={`shrink-0 ${className}`} fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><path d={PATHS[name]} /></svg>
)
