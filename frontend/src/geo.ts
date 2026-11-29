import type { Loc } from './types'

export type Consent = 'allowed' | 'declined' | null
const KEY = 'nvk.location'

export function loadConsent(): Consent {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'allowed' || v === 'declined' ? v : null
  } catch {
    return null
  }
}

export function saveConsent(v: Consent) {
  try {
    if (v) localStorage.setItem(KEY, v)
    else localStorage.removeItem(KEY)
  } catch { /* storage blocked: choice lives in component state only */ }
}

/** Resolves null (never rejects) when unsupported, denied or slower than 5 s. */
export function getPosition(): Promise<Loc | null> {
  return new Promise((resolve) => {
    try {
      if (!navigator.geolocation) return resolve(null)
      navigator.geolocation.getCurrentPosition(
        (p) => resolve({ lat: p.coords.latitude, lng: p.coords.longitude, accuracy: Math.round(p.coords.accuracy) }),
        () => resolve(null),
        { timeout: 5000, maximumAge: 10000, enableHighAccuracy: true },
      )
    } catch {
      resolve(null)
    }
  })
}
