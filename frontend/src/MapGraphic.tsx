import { useEffect, useState } from 'react'
import type { AttendanceResult } from './types'
import { fmtDuration, fmtMetres, fmtTime } from './format'

const W = 300, H = 180, CX = W / 2, CY = H / 2, R = 56

/** Where the user dot lands, in SVG px relative to the site pin. Distance is to scale with the circle, clamped to the frame. */
function offset(a: AttendanceResult): { x: number; y: number } | null {
  if (a.distance_m == null || a.lat == null || a.lng == null || a.site_lat == null || a.site_lng == null) return null
  const dx = (a.lng - a.site_lng) * Math.cos((a.site_lat * Math.PI) / 180)
  const dy = a.lat - a.site_lat // north is up, so screen y is inverted
  const len = Math.hypot(dx, dy)
  const ux = len ? dx / len : 1
  const uy = len ? -dy / len : 0
  const px = Math.max((a.distance_m / (a.radius_m || 100)) * R, 0)
  return {
    x: Math.max(14 - CX, Math.min(CX - 14, ux * px)),
    y: Math.max(14 - CY, Math.min(CY - 14, uy * px)),
  }
}

export const CHIP: Record<string, { text: string; cls: string; icon: string }> = {
  'inside site': { text: 'Inside site', cls: 'in', icon: 'M5 12.5l4.5 4.5L19 7' },
  'outside site': { text: 'Outside site', cls: 'out', icon: 'M12 7v6M12 17h.01' },
  'not captured': { text: 'Location not captured', cls: 'none', icon: 'M6 12h12' },
  'site has no location': { text: 'Location not captured', cls: 'none', icon: 'M6 12h12' },
}

export function StatusChip({ status }: { status: string }) {
  const c = CHIP[status] ?? CHIP['not captured']
  return (
    <span className={`loc-chip ${c.cls}`}>
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={c.icon} /></svg>
      {c.text}
    </span>
  )
}

export function MapGraphic({ a }: { a: AttendanceResult }) {
  const target = offset(a)
  const [go, setGo] = useState(false)
  useEffect(() => {
    setGo(false)
    const id = requestAnimationFrame(() => requestAnimationFrame(() => setGo(true)))
    return () => cancelAnimationFrame(id)
  }, [a.ts, a.lat, a.lng])
  const chip = CHIP[a.location_status] ?? CHIP['not captured']
  const label =
    a.distance_m != null ? `${fmtMetres(a.distance_m)} from site, radius ${fmtMetres(a.radius_m)}` : 'Location not captured'
  const dot = target ? (go ? target : { x: 0, y: 0 }) : null
  const lx = Math.max(60, Math.min(W - 60, CX + (target?.x ?? 0)))
  const ly = (target?.y ?? 0) > 0 ? CY + (target?.y ?? 0) - 16 : CY + (target?.y ?? 0) + 26

  return (
    <svg className="map" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Map: ${chip.text}. ${label}.`}>
      <defs>
        <pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
          <path d="M20 0H0V20" fill="none" stroke="var(--map-grid)" strokeWidth="1" />
        </pattern>
      </defs>
      <rect width={W} height={H} rx="14" fill="var(--map-bg)" />
      <rect width={W} height={H} rx="14" fill="url(#grid)" />
      <circle cx={CX} cy={CY} r={R} className={`map-zone ${chip.cls}`} />
      <circle cx={CX} cy={CY} r={R} fill="none" stroke="var(--map-line)" strokeWidth="2" strokeDasharray="6 5" />
      <g transform={`translate(${CX} ${CY})`}>
        <path d="M0 0c-9-11-12-16-12-22a12 12 0 0 1 24 0c0 6-3 11-12 22z" transform="translate(0 -1)" fill="var(--map-pin)" stroke="#fff" strokeWidth="2" />
        <circle cy="-23" r="4.5" fill="#fff" />
      </g>
      {dot && (
        <g className="map-user" style={{ transform: `translate(${CX + dot.x}px, ${CY + dot.y}px)` }}>
          <circle r="14" className={`map-pulse ${chip.cls}`} />
          <circle r="7" className={`map-dot ${chip.cls}`} />
        </g>
      )}
      <text x={target ? lx : CX} y={target ? ly : H - 14} textAnchor="middle" className="map-label">{label}</text>
    </svg>
  )
}

export function AttendanceCard({ a }: { a: AttendanceResult }) {
  const out = a.kind === 'out'
  const mapUrl = a.lat != null && a.lng != null ? `https://www.google.com/maps?q=${a.lat},${a.lng}` : null
  return (
    <div className="att-card" aria-label="Attendance result">
      <MapGraphic a={a} />
      <div className="att-row">
        <StatusChip status={a.location_status} />
        <strong>{out ? 'Checked out' : 'Checked in'}</strong>
      </div>
      <p className="att-sub">
        {fmtTime(a.ts)} at {a.site}
        {out && a.duration_min != null && <><br />On site for {fmtDuration(a.duration_min)}</>}
      </p>
      {mapUrl && (
        <a className="att-link" href={mapUrl} target="_blank" rel="noopener noreferrer">
          Open in Google Maps<span className="sr"> (opens in a new tab)</span>
        </a>
      )}
    </div>
  )
}
