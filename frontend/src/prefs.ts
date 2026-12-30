import { useCallback, useState } from 'react'

/** Display and behaviour preferences: per device (a phone and a Mac can differ), kept in localStorage. */
export type Settings = {
  nav: 'dropdown' | 'tabs'
  gauge: boolean
  alwaysControls: boolean
  sort: 'smart' | 'size' | 'rating'
  defaultLevel: number // re-encode level preset on the back of the card (-2..2)
  confirmDelete: boolean
  notifyEncoded: boolean
  haptics: boolean
  lefty: boolean // mirror: swipe right = delete, left = keep
  listSwipe: boolean // swipe a block of the list view to delete or keep
  minSize: number // Go: cards lighter than this are not shown (0 = all)
}

export const DEFAULTS: Settings = {
  nav: 'dropdown',
  gauge: true,
  alwaysControls: false,
  sort: 'smart',
  defaultLevel: 0,
  confirmDelete: false,
  notifyEncoded: true,
  haptics: true,
  lefty: false,
  listSwipe: true,
  minSize: 0,
}

const KEY = 'sweeprr.settings'

/** Unknown keys and wrong types fall back to the defaults: an old or hand-edited value never breaks the app. */
export function load(raw: string | null): Settings {
  let saved: Record<string, unknown> = {}
  try {
    saved = raw ? JSON.parse(raw) : {}
  } catch {
    // corrupt value: defaults
  }
  const out = { ...DEFAULTS }
  for (const k of Object.keys(DEFAULTS) as (keyof Settings)[]) {
    if (typeof saved[k] === typeof DEFAULTS[k]) (out as Record<string, unknown>)[k] = saved[k]
  }
  if (!['dropdown', 'tabs'].includes(out.nav)) out.nav = DEFAULTS.nav
  if (!['smart', 'size', 'rating'].includes(out.sort)) out.sort = DEFAULTS.sort
  out.defaultLevel = Math.max(-2, Math.min(2, Math.round(out.defaultLevel)))
  if (![0, 1, 5].includes(out.minSize)) out.minSize = DEFAULTS.minSize
  return out
}

export function useSettings() {
  const [settings, setSettings] = useState<Settings>(() => load(localStorage.getItem(KEY)))
  const update = useCallback(<K extends keyof Settings>(key: K, value: Settings[K]) => {
    setSettings((s) => {
      const next = { ...s, [key]: value }
      localStorage.setItem(KEY, JSON.stringify(next))
      return next
    })
  }, [])
  return [settings, update] as const
}

/** True when opened from the home screen icon (installed), false in a browser tab. */
export const isStandalone = () =>
  window.matchMedia('(display-mode: standalone)').matches || (navigator as Navigator & { standalone?: boolean }).standalone === true
