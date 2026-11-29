import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'
import type { Health, Loc, Pipeline, Setup } from './types'
import Demo from './Demo'
import LeftPanel from './LeftPanel'
import Phone from './Phone'
import StatusStrip from './StatusStrip'
import Workflow from './Workflow'
import { getPosition, loadConsent, saveConsent } from './geo'
import type { Consent } from './geo'

const STEP_MS = 350
const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches


export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [hErr, setHErr] = useState(false)
  const [setup, setSetup] = useState<Setup | null>(null)
  const [showSetup, setShowSetup] = useState(false)
  const [data, setData] = useState<Pipeline | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [shown, setShown] = useState(0)
  const [rev, setRev] = useState(0)
  const [consent, setConsent] = useState<Consent>(loadConsent)
  const [locNote, setLocNote] = useState<string | null>(null)
  const timer = useRef<ReturnType<typeof setInterval>>()

  const refresh = useCallback(() => { setRev((n) => n + 1); return api.setup().then(setSetup).catch(() => {}) }, [])
  const loadHealth = useCallback(() => {
    api.health().then((h) => { setHealth(h); setHErr(false) }).catch(() => setHErr(true))
  }, [])
  useEffect(() => {
    loadHealth()
    refresh()
  }, [loadHealth, refresh])
  useEffect(() => () => clearInterval(timer.current), [])

  /** Presentational: reveal stages one by one after the response has arrived. */
  function present(d: Pipeline) {
    clearInterval(timer.current)
    setData(d)
    if (reduced()) { setShown(6); return }
    setShown(0)
    let i = 0
    timer.current = setInterval(() => {
      i++
      setShown(i)
      if (i >= 6) clearInterval(timer.current)
    }, STEP_MS)
  }

  async function run(fn: () => Promise<Pipeline>) {
    setBusy(true)
    setError(null)
    setData(null)
    setShown(0)
    try {
      present(await fn())
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Request failed')
    } finally {
      setBusy(false)
      refresh()
    }
  }

  /** Fresh position before each send; null (never an error) when off, denied or slower than 5 s. */
  async function currentLoc(): Promise<Loc | null> {
    if (consent !== 'allowed') return null
    const p = await getPosition()
    setLocNote(p ? null : 'Could not get your location. Attendance will be saved as not captured.')
    return p
  }
  async function allow() {
    setLocNote(null)
    const p = await getPosition()
    if (p) { setConsent('allowed'); saveConsent('allowed') } else { setConsent('declined'); setLocNote('Location unavailable or blocked. Attendance is saved as not captured.') }
  }
  function decline() { setConsent('declined'); setLocNote(null); saveConsent('declined') }

  const id = data?.action_id ?? ''
  // approve/reject keep the card; skip clearing so the phone does not flicker
  async function update(fn: () => Promise<Pipeline>) {
    setBusy(true)
    setError(null)
    try { present(await fn()) } catch (e) { setError(e instanceof Error ? e.message : 'Request failed') } finally { setBusy(false); refresh() }
  }

  function clear() {
    clearInterval(timer.current)
    setData(null)
    setShown(0)
    setError(null)
  }
  const empty = !!setup && !setup.sites.length

  return (
    <div className="app">
      <StatusStrip health={health} err={hErr} onHealth={loadHealth} />
      <button className="btn setup-toggle" aria-expanded={showSetup} onClick={() => setShowSetup(!showSetup)}>
        {showSetup ? 'Hide menu' : 'Menu: sites, stock, checklist, attendance, data'}
      </button>
      <main className="main">
        <div className={`left ${showSetup ? 'open' : ''}`}>
          <LeftPanel setup={setup} busy={busy} rev={rev} onChange={refresh} onClear={clear} />
        </div>
        <Phone
          busy={busy}
          data={data}
          empty={empty}
          onDemo={() => api.demo().catch((e) => setError(e instanceof Error ? e.message : 'Failed')).finally(refresh)}
          error={error}
          consent={consent}
          locNote={locNote}
          onAllow={allow}
          onDecline={decline}
          rev={rev}
          onVoice={(b) => run(async () => api.voice(b, await currentLoc()))}
          onAct={(k) => update(() => (k === 'approve' ? api.approve(id) : api.reject(id)))}
        />
        <Workflow data={data} busy={busy} shown={shown} noMic={health?.stt.mode === 'none' || health?.stt.mode === 'key not set' || new URLSearchParams(location.search).has('text')} sites={setup?.sites.map((s) => s.name) ?? []} onText={(t) => run(async () => api.text(t, await currentLoc()))} />
      </main>
      <Demo site={setup?.sites[0]?.name} />
    </div>
  )
}
