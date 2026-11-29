import { useState } from 'react'
import { api } from './api'
import { getPosition } from './geo'
import { SiteGroup } from './SiteGroup'
import type { Setup, SetupSite } from './types'

export type Go = (fn: () => Promise<unknown>, after?: () => void) => Promise<void>

function LocationEditor({ site, go, onDone }: { site: SetupSite; go: Go; onDone: () => void }) {
  const [lat, setLat] = useState(site.lat?.toString() ?? '')
  const [lng, setLng] = useState(site.lng?.toString() ?? '')
  const [rad, setRad] = useState(site.radius_m?.toString() ?? '100')
  const [msg, setMsg] = useState<string | null>(null)
  const [locating, setLocating] = useState(false)

  async function here() {
    setLocating(true)
    setMsg(null)
    const p = await getPosition()
    setLocating(false)
    if (!p) return setMsg('Could not get your location. Check browser permission.')
    setLat(p.lat.toFixed(6))
    setLng(p.lng.toFixed(6))
  }
  const save = (clear: boolean) => {
    const la = Number(lat), ln = Number(lng), r = Number(rad)
    if (!clear && (lat === '' || lng === '' || !(la >= -90 && la <= 90) || !(ln >= -180 && ln <= 180) || !(r > 0)))
      return setMsg('Enter latitude (-90 to 90), longitude (-180 to 180) and a radius above 0.')
    setMsg(null)
    go(() => api.patchSite(site.name, clear ? { lat: null, lng: null, radius_m: null } : { lat: la, lng: ln, radius_m: r }), onDone)
  }
  return (
    <div className="loc-edit">
      <div className="loc-grid">
        <label>Latitude<input inputMode="decimal" value={lat} onChange={(e) => setLat(e.target.value)} /></label>
        <label>Longitude<input inputMode="decimal" value={lng} onChange={(e) => setLng(e.target.value)} /></label>
        <label>Radius (m)<input inputMode="numeric" value={rad} onChange={(e) => setRad(e.target.value)} /></label>
      </div>
      <button className="btn tap wide" onClick={here} disabled={locating}>{locating ? 'Locating...' : 'Use my current location'}</button>
      <div className="inline">
        <button className="btn primary tap grow" onClick={() => save(false)}>Save</button>
        {site.lat != null && <button className="btn tap grow" onClick={() => save(true)}>Clear</button>}
        <button className="btn tap grow" onClick={onDone}>Cancel</button>
      </div>
      {msg && <div className="err" role="alert">{msg}</div>}
    </div>
  )
}

function SiteRow({ s, go }: { s: SetupSite; go: Go }) {
  const [edit, setEdit] = useState(false)
  const coords = s.lat != null ? `${s.lat.toFixed(4)}, ${s.lng?.toFixed(4)}\u00a0·\u00a0${s.radius_m ?? 100}\u00a0m` : 'No coordinates'
  return (
    <div className="site-row">
      <div className="row-line">
        <div className="row-main">
          <strong>{s.name}</strong>
          <span className="muted small">{coords}</span>
        </div>
        <button className="icon-btn" onClick={() => setEdit(!edit)} aria-expanded={edit} aria-label="Edit coordinates" title="Edit coordinates">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 20h4L19 9l-4-4L4 16v4z" /><path d="M13.5 6.5l4 4" /></svg>
        </button>
        <button className="btn small danger tap" onClick={() => go(() => api.delSite(s.name))} aria-label={`Delete site ${s.name}`}>Delete</button>
      </div>
      {edit && <LocationEditor key={`${s.lat}|${s.lng}|${s.radius_m}`} site={s} go={go} onDone={() => setEdit(false)} />}
    </div>
  )
}

function AddMaterial({ site, units, go }: { site: string; units: Setup['units']; go: Go }) {
  const [name, setName] = useState('')
  const [unit, setUnit] = useState('')
  const [open, setOpen] = useState('0')
  return (
    <form
      className="inline wrap"
      onSubmit={(e) => {
        e.preventDefault()
        const q = Number(open)
        if (name.trim() && q >= 0) go(() => api.addMaterial({ site, name: name.trim(), unit: unit || units[0]?.code, opening_stock: q }), () => setName(''))
      }}
    >
      <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Material" aria-label={`Material name for ${site}`} />
      <select value={unit || units[0]?.code} onChange={(e) => setUnit(e.target.value)} aria-label={`Unit for ${site}`}>
        {units.map((u) => <option key={u.code}>{u.code}</option>)}
      </select>
      <input type="number" min="0" step="any" value={open} onChange={(e) => setOpen(e.target.value)} aria-label={`Opening stock for ${site}`} className="num-in" />
      <button className="btn primary tap" type="submit" disabled={!name.trim()}>Add material</button>
    </form>
  )
}

const emptyHint = <p className="muted">Nothing here yet. Open Setup, then Demo data, and choose Load demo data, or add one below.</p>

export function SitesSection({ sites, go }: { sites: SetupSite[]; go: Go }) {
  const [site, setSite] = useState('')
  return (
    <section className="card" aria-label="Sites">
      {!sites.length && emptyHint}
      {sites.map((s) => <SiteRow key={s.name} s={s} go={go} />)}
      <form className={`inline ${sites.length ? 'after-list' : ''}`} onSubmit={(e) => { e.preventDefault(); if (site.trim()) go(() => api.addSite(site.trim()), () => setSite('')) }}>
        <input value={site} onChange={(e) => setSite(e.target.value)} placeholder="New site name" aria-label="New site name" />
        <button className="btn primary tap" type="submit" disabled={!site.trim()}>Add site</button>
      </form>
    </section>
  )
}

const Cross = () => <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>

export function StockSection({ sites, units, go }: { sites: SetupSite[]; units: Setup['units']; go: Go }) {
  if (!sites.length) return <section className="card" aria-label="Stock">{emptyHint}</section>
  return (
    <div className="groups">
      {sites.map((s, i) => (
        <SiteGroup key={s.name} section="Materials" name={s.name} count={s.materials.length} first={i === 0}>
          {s.materials.length ? (
            <ul className="plain mat-list">
              {s.materials.map((m) => (
                <li key={m.id} className="row-line">
                  <div className="row-main"><strong>{m.name}</strong><span className="muted small">{m.unit} · opening {m.opening_stock}</span></div>
                  <button className="x-btn" onClick={() => go(() => api.delMaterial(m.id))} aria-label={`Delete ${m.name} at ${s.name}`} title="Delete"><Cross /></button>
                </li>
              ))}
            </ul>
          ) : <p className="muted">No materials.</p>}
          <div className={s.materials.length ? 'after-list' : ''}><AddMaterial site={s.name} units={units} go={go} /></div>
        </SiteGroup>
      ))}
    </div>
  )
}

export function DemoSection({ hasSites, busy, go, onClear }: { hasSites: boolean; busy: boolean; go: Go; onClear: () => void }) {
  const [confirm, setConfirm] = useState(false)
  return (
    <section className="card" aria-label="Demo data">
      <div className="inline wrap">
        <button className="btn primary tap" onClick={() => go(api.demo)} disabled={busy}>Load demo data</button>
        {!confirm ? (
          <button className="btn danger tap" onClick={() => setConfirm(true)} disabled={busy || !hasSites}>Wipe setup</button>
        ) : (
          <>
            <span className="warn">Delete all sites, materials and history?</span>
            <button className="btn danger tap" onClick={() => go(api.wipe, () => { setConfirm(false); onClear() })}>Confirm wipe</button>
            <button className="btn tap" onClick={() => setConfirm(false)}>Cancel</button>
          </>
        )}
      </div>
      <p className="muted">Demo data adds a sample site (Tower A) with materials, a work checklist and a fixed demo location (Bengaluru, labelled demo).</p>
    </section>
  )
}
