import { SiteGroup } from './SiteGroup'
import { useEffect, useState, type FormEvent } from 'react'
import { api } from './api'
import type { StatusItem } from './types'
import { fmtTime } from './format'
import DeleteCross from './DeleteCross'

const errText = (e: unknown) => (e instanceof Error ? e.message : 'Failed')

/** Setup: the standard work checkpoints (add, delete). */
export default function Checklist({ rev, onChange }: { rev: number; onChange: () => void }) {
  const [cps, setCps] = useState<string[]>([])
  const [err, setErr] = useState(false)
  const [name, setName] = useState('')
  const [cpErr, setCpErr] = useState<string | null>(null)
  const loadCps = () => api.setup().then((s) => setCps(s.checkpoints ?? []))
  useEffect(() => { loadCps().then(() => setErr(false)).catch(() => setErr(true)) }, [rev])
  const add = (e: FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    setCpErr(null)
    api.addCheckpoint(name).then(() => { setName(''); return loadCps() }).then(onChange).catch((x) => setCpErr(errText(x)))
  }
  const del = (c: string) => {
    setCpErr(null)
    api.delCheckpoint(c).then(loadCps).then(onChange).catch((x) => setCpErr(errText(x)))
  }
  if (err) return <div className="err" role="alert">Could not load the checklist.</div>
  return (
    <section className="card" aria-label="Checklist">
      {cps.length ? (
        <div className="chips">
          {cps.map((c) => (
            <span key={c} className="chip chip-del">
              {c}
              <button className="link-btn" aria-label={`Remove checklist item ${c}`} onClick={() => del(c)}>×</button>
            </span>
          ))}
        </div>
      ) : (
        <p className="muted">No checklist yet. Open Demo data and choose Load demo data to add the standard list.</p>
      )}
      <form className={`text-row ${cps.length ? 'after-list' : ''}`} onSubmit={add}>
        <input aria-label="New checklist item" placeholder="Add a checklist item" maxLength={40} value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn tap" type="submit" disabled={!name.trim()}>Add</button>
      </form>
      {cpErr && <div className="err" role="alert">{cpErr}</div>}
    </section>
  )
}

/** My Data: work items per site with bars. */
export function Progress({ rev, site, onChange }: { rev: number; site?: string; onChange: () => void }) {
  const [items, setItems] = useState<StatusItem[] | null>(null)
  const [err, setErr] = useState(false)
  const load = () => api.statusItems().then((x) => { setItems(x); setErr(false) }).catch(() => setErr(true))
  useEffect(() => { load() }, [rev])
  if (err) return <div className="err" role="alert">Could not load progress.</div>
  if (items && !items.length)
    return <section className="card" aria-label="Progress"><p className="muted">No progress yet. Say "slab work at {site ?? 'your first site'} is 60 percent done".</p></section>
  const sites = [...new Set((items ?? []).map((i) => i.site))]
  return (
    <div className="groups">
      {sites.map((s, n) => (
        <SiteGroup key={s} section="Progress" name={s} count={items!.filter((i) => i.site === s).length} first={n === 0}>
          <ul className="plain">
            {items!.filter((i) => i.site === s).map((i) => (
              <li key={i.id} className="work">
                <div className="rec-top">
                  <span><strong>{i.task}</strong>{i.known === false && <> <span className="unknown-tag">not in checklist</span></>}</span>
                  <span className="row-line"><span className="pct">{Math.round(i.percent)}%</span><DeleteCross label={`Delete progress entry ${i.task} at ${s}`} onDelete={() => api.delStatusItem(i.id).then(load).then(onChange)} /></span>
                </div>
                <div className="bar" role="progressbar" aria-label={`${i.task} at ${s}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(i.percent)}>
                  <span style={{ width: `${Math.max(0, Math.min(100, i.percent))}%` }} />
                </div>
                <div className="muted small">Updated {fmtTime(i.updated_at)}{i.note ? `. ${i.note}` : ''}</div>
              </li>
            ))}
          </ul>
        </SiteGroup>
      ))}
    </div>
  )
}
