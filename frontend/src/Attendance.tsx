import { useEffect, useState } from 'react'
import { api } from './api'
import type { AttendanceList } from './types'
import { fmtMetres, fmtTime } from './format'
import { StatusChip } from './MapGraphic'
import DeleteCross from './DeleteCross'

export default function Attendance({ rev, site, onChange }: { rev: number; site?: string; onChange: () => void }) {
  const [d, setD] = useState<AttendanceList | null>(null)
  const [err, setErr] = useState(false)
  const load = () => api.attendance().then((x) => { setD(x); setErr(false) }).catch(() => setErr(true))
  useEffect(() => { load() }, [rev])
  if (err) return <div className="err" role="alert">Could not load attendance.</div>
  return (
    <div className="stack">
      <section className="card" aria-labelledby="on-h">
        <h3 id="on-h" className="card-title">On site now{d ? ` (${d.on_site.reduce((n, r) => n + (r.headcount || 1), 0)})` : ''}</h3>
        {d?.on_site.length ? (
          <ul className="plain">
            {d.on_site.map((r) => (
              <li key={`${r.site}|${r.person}`}>
                <span><strong>{r.person}</strong>{r.headcount > 1 ? ` (${r.headcount})` : ''} at {r.site}</span>
                <span className="muted">since {fmtTime(r.since)}</span>
              </li>
            ))}
          </ul>
        ) : <p className="muted">Nobody is checked in. Say "check me in at {site ?? 'your first site'}".</p>}
      </section>
      <section className="card" aria-labelledby="rec-h">
        <h3 id="rec-h" className="card-title">Recent records</h3>
        {d?.recent.length ? (
          <ul className="plain">
            {d.recent.map((r) => (
              <li key={r.id} className="rec">
                <div className="rec-top">
                  <span><strong>{r.person}</strong> checked {r.kind} at {r.site}</span>
                  <span className="row-line"><span className="muted">{fmtTime(r.ts)}</span><DeleteCross label={`Delete attendance record: ${r.person} checked ${r.kind} at ${r.site}`} onDelete={() => api.delAttendance(r.id).then(load).then(onChange)} /></span>
                </div>
                <div className="rec-sub">
                  <StatusChip status={r.location_status} />
                  {r.distance_m != null && <span className="muted">{fmtMetres(r.distance_m)} from site</span>}
                </div>
              </li>
            ))}
          </ul>
        ) : <p className="muted">No records yet.</p>}
      </section>
    </div>
  )
}
