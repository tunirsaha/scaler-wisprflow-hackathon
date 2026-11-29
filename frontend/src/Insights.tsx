import { useEffect, useState } from 'react'
import { api } from './api'
import type { Insights as Data } from './types'
import { fmtQty } from './format'

const LEVEL = { critical: 'Critical', soon: 'Soon', ok: 'OK' } as const
const LEVEL_CLS = { critical: 'b-failed', soon: 'b-warning', ok: 'b-waiting' } as const

export default function Insights({ rev }: { rev: number }) {
  const [d, setD] = useState<Data | null>(null)
  const [err, setErr] = useState(false)
  useEffect(() => { api.insights().then((x) => { setD(x); setErr(false) }).catch(() => setErr(true)) }, [rev])
  if (err) return <div className="err" role="alert">Could not load insights.</div>
  if (!d) return null
  return (
    <>
      <section className="card" aria-label="Stock forecast">
        <h3 className="card-title">Stock forecast (estimate)</h3>
        {d.forecast.length ? (
          <ul className="plain">
            {d.forecast.map((r) => (
              <li key={`${r.site}|${r.material}`} className="work">
                <div className="rec-top">
                  <span><strong>{r.material}</strong> <span className="muted">{r.site}</span></span>
                  <span className={`badge ${LEVEL_CLS[r.level]}`}>{LEVEL[r.level]}</span>
                </div>
                {r.days_left != null && (
                  <div className="bar" role="progressbar" aria-label={`Days left for ${r.material} at ${r.site}`} aria-valuemin={0} aria-valuemax={14} aria-valuenow={Math.min(14, r.days_left)}>
                    <span style={{ width: `${Math.max(2, Math.min(100, (r.days_left / 14) * 100))}%` }} />
                  </div>
                )}
                <div className="small muted">
                  {r.days_left == null
                    ? `No recent use, so no days-left estimate. In stock: ${fmtQty(r.stock, r.unit)}.`
                    : `About ${Math.round(r.days_left * 10) / 10} ${r.days_left === 1 ? 'day' : 'days'} left at ${fmtQty(r.daily_rate, r.unit, 1)} a day.${r.suggested_reorder > 0 ? ` Suggested reorder: ${fmtQty(r.suggested_reorder, r.unit, 1)}.` : ''}`}
                </div>
              </li>
            ))}
          </ul>
        ) : <p className="muted">No forecast yet. It needs issue history: issue some material by voice, or load demo data (adds 7 days of demo history).</p>}
      </section>
      <section className="card" aria-label="Unusual issues">
        <h3 className="card-title">Unusual issues</h3>
        {d.unusual.length ? (
          <ul className="plain">
            {d.unusual.map((r) => (
              <li key={`${r.action_id}|${r.ts}`}>
                {fmtQty(r.quantity, r.unit)} of {r.material} at {r.site}, about {Math.round(r.ratio)}x the typical {fmtQty(r.typical, r.unit)}
              </li>
            ))}
          </ul>
        ) : <p className="muted">Nothing unusual. A check needs at least 5 days of issue history.</p>}
      </section>
      <p className="muted small">Method: {d.method}.{d.uses_demo_history ? ' Includes demo history.' : ''}</p>
    </>
  )
}
