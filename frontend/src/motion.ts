import { useSyncExternalStore } from 'react'

const KEY = 'dagsmith-motion', CHANGED = 'dagsmith-motion-changed'

/** Nothing may move by itself. Your own choice in the top bar wins. Without one, the system's wish counts. */
export function isStill() {
  const mine = localStorage.getItem(KEY)
  return mine ? mine === 'off' : window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
}

/** index.css stops every animation while <html> has data-still="true". */
export const applyMotion = () => { document.documentElement.dataset.still = String(isStill()) }

export function setMotion(on: boolean) {
  localStorage.setItem(KEY, on ? 'on' : 'off')
  applyMotion()
  dispatchEvent(new Event(CHANGED))
}

const follow = (run: () => void) => { addEventListener(CHANGED, run); return () => removeEventListener(CHANGED, run) }
export const useStill = () => useSyncExternalStore(follow, isStill)
