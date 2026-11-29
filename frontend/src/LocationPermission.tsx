import { useEffect, useState } from 'react'
import { api } from './api'
import type { Consent } from './geo'

const Pin = ({ size = 14 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z" /><circle cx="12" cy="9.5" r="2.5" />
  </svg>
)

/** Compact pair under the phone title: location pill (reopens consent) and check-in chip. */
export function PhoneChips(p: { consent: Consent; rev: number; asking: boolean; onReopen: () => void }) {
  const [site, setSite] = useState<string | null | undefined>(undefined)
  useEffect(() => {
    api.attendance().then((a) => setSite(a.on_site.find((r) => r.person === 'You')?.site ?? null)).catch(() => setSite(undefined))
  }, [p.rev])
  const on = p.consent === 'allowed'
  return (
    <div className="pchips">
      {!p.asking && (
        <button className={`pchip ${on ? 'on' : ''}`} onClick={p.onReopen} aria-label={`${on ? 'Location on' : 'Location off'}. Change location setting`}>
          <Pin />{on ? 'Location on' : 'Location off'}
        </button>
      )}
      {site !== undefined && (
        <span className={`pchip static ${site ? 'in' : ''}`} role="status">
          <span className="dot" aria-hidden="true" />{site ? `Checked in at ${site}` : 'Not checked in'}
        </span>
      )}
    </div>
  )
}

export default function LocationPermission(p: {
  asking: boolean
  note: string | null
  busy: boolean
  onAllow: () => void
  onDecline: () => void
}) {
  return (
    <>
      {p.asking && (
        <section className="loc-card" aria-labelledby="loc-title">
          <span className="loc-ico"><Pin size={22} /></span>
          <div className="loc-text">
            <strong id="loc-title">Location for attendance</strong>
            <p>Used only when you check in or out. Captured on your phone, not verified.</p>
          </div>
          <div className="loc-btns">
            <button className="btn primary tap" onClick={p.onAllow} disabled={p.busy} aria-label="Allow location for attendance">Allow</button>
            <button className="btn tap" onClick={p.onDecline} aria-label="Not now, do not use location">Not now</button>
          </div>
        </section>
      )}
      {p.note && <p className="loc-note" role="status">{p.note}</p>}
    </>
  )
}
