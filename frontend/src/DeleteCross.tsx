import { useState } from 'react'

/** Small cross (same style as the stock cross) with an inline confirm; errors show inline. */
export default function DeleteCross({ label, onDelete }: { label: string; onDelete: () => Promise<unknown> }) {
  const [ask, setAsk] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  async function yes() {
    setBusy(true)
    setErr(null)
    try { await onDelete() } catch (e) { setErr(e instanceof Error ? e.message : 'Delete failed'); setAsk(false) }
    setBusy(false)
  }
  if (ask)
    return (
      <span className="del-ask" role="group" aria-label={`Confirm ${label}`}>
        <span className="warn small">Delete?</span>
        <button className="btn small danger" onClick={yes} disabled={busy}>Yes</button>
        <button className="btn small" onClick={() => setAsk(false)} disabled={busy}>No</button>
      </span>
    )
  return (
    <>
      <button className="x-btn" onClick={() => { setErr(null); setAsk(true) }} aria-label={label} title="Delete">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
      </button>
      {err && <span className="err del-err" role="alert">{err}</span>}
    </>
  )
}
