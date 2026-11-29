import { useEffect, useState } from 'react'
import { api } from './api'
import type { ActionRow, PurchaseRequest, SetupSite } from './types'
import { fmtQty, fmtTime } from './format'
import { SiteGroup } from './SiteGroup'
import type { Go } from './SetupPanel'

export function CurrentStock({ sites }: { sites: SetupSite[] }) {
  if (!sites.length) return <section className="card" aria-label="Current stock"><p className="muted">No stock yet. Open Setup, then Demo data, and choose Load demo data.</p></section>
  return (
    <div className="groups">
      {sites.map((s, i) => (
        <SiteGroup key={s.name} section="Current stock" name={s.name} count={s.materials.length} first={i === 0}>
          {s.materials.length ? (
            <ul className="plain">
              {s.materials.map((m) => (
                <li key={m.id} className="row-line">
                  <strong className="row-main">{m.name}</strong>
                  <span className="stock-now"><b>{m.stock}</b> {m.unit}</span>
                  <span className="muted small stock-open">opening {m.opening_stock}</span>
                </li>
              ))}
            </ul>
          ) : <p className="muted">No materials.</p>}
        </SiteGroup>
      ))}
    </div>
  )
}

export function Activity({ rev }: { rev: number }) {
  const [rows, setRows] = useState<ActionRow[] | null>(null)
  const [err, setErr] = useState(false)
  useEffect(() => { api.actions().then((x) => { setRows(x.slice(0, 10)); setErr(false) }).catch(() => setErr(true)) }, [rev])
  if (err) return <div className="err" role="alert">Could not load recent activity.</div>
  if (rows && !rows.length) return <section className="card" aria-label="Recent activity"><p className="muted">Nothing yet. Tap the mic on the phone and speak.</p></section>
  return (
    <section className="card" aria-label="Recent activity">
      <ul className="plain">
        {(rows ?? []).map((r) => (
          <li key={r.id} className="rec">
            <div className="rec-top">
              <span><strong>{(r.intent ?? 'unknown').replace(/_/g, ' ').toLowerCase()}</strong></span>
              <span className="muted">{fmtTime(r.created_at)}</span>
            </div>
            <div className="rec-sub"><span className={`badge b-${r.status.split('_')[0]}`}>{r.status.replace(/_/g, ' ')}</span></div>
            <div className="small muted">{r.message ?? r.utterance ?? ''}</div>
          </li>
        ))}
      </ul>
    </section>
  )
}

export function Requisitions({ rev }: { rev: number }) {
  const [rows, setRows] = useState<PurchaseRequest[] | null>(null)
  const [err, setErr] = useState(false)
  useEffect(() => { api.purchaseRequests().then((x) => { setRows(x); setErr(false) }).catch(() => setErr(true)) }, [rev])
  if (err) return <div className="err" role="alert">Could not load requisitions.</div>
  if (rows && !rows.length) return <section className="card" aria-label="Requisitions"><p className="muted">No requisitions yet. A shortage you approve on the phone raises one.</p></section>
  return (
    <section className="card" aria-label="Requisitions">
      <ul className="plain">
        {(rows ?? []).map((r) => (
          <li key={r.id} className="rec">
            <div className="rec-top">
              <span><strong>{r.ref}</strong> {r.site}</span>
              <span className="muted">{fmtTime(r.created_at)}</span>
            </div>
            <div className="rec-sub">
              <span>{fmtQty(r.quantity, r.unit)} {r.material}</span>
              <span className="badge b-pending">{r.status === 'raised' ? 'Raised to manager' : r.status}</span>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

export function ResetSection({ busy, go, onClear }: { busy: boolean; go: Go; onClear: () => void }) {
  const [confirm, setConfirm] = useState(false)
  return (
    <section className="card" aria-label="Reset transactions">
      <p className="muted" style={{ marginTop: 0 }}>Clears receipts, issues, attendance and progress. Sites, materials and the checklist stay.</p>
      <div className="inline wrap">
        {!confirm ? (
          <button className="btn danger tap" onClick={() => setConfirm(true)} disabled={busy}>Reset transactions</button>
        ) : (
          <>
            <span className="warn">Reset all transactions?</span>
            <button className="btn danger tap" onClick={() => go(api.reset, () => { setConfirm(false); onClear() })}>Confirm reset</button>
            <button className="btn tap" onClick={() => setConfirm(false)}>Cancel</button>
          </>
        )}
      </div>
    </section>
  )
}
