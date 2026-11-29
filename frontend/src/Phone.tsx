import Wordmark from './Wordmark'
import { useEffect, useRef, useState } from 'react'
import type { Pipeline } from './types'
import LocationPermission, { PhoneChips } from './LocationPermission'
import PhoneStatusBar from './PhoneStatusBar'
import { AttendanceCard } from './MapGraphic'
import type { Consent } from './geo'

const SUMMARY = ['STATUS_UPDATE', 'STATUS_QUERY', 'MATERIAL_TRANSFER']

function useElapsed(active: boolean) {
  const [s, setS] = useState(0)
  useEffect(() => {
    if (!active) return
    setS(0)
    const t0 = Date.now()
    const i = setInterval(() => setS(Math.floor((Date.now() - t0) / 1000)), 250)
    return () => clearInterval(i)
  }, [active])
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}

export default function Phone(p: {
  busy: boolean
  data: Pipeline | null
  empty: boolean
  onDemo: () => void
  error: string | null
  onVoice: (b: Blob) => void
  onAct: (k: 'approve' | 'reject') => void
  consent: Consent
  locNote: string | null
  onAllow: () => void
  onDecline: () => void
  rev: number
}) {
  const [reopen, setReopen] = useState(false)
  const asking = p.consent === null || reopen
  const [rec, setRec] = useState(false)
  const [micErr, setMicErr] = useState<string | null>(null)
  const mr = useRef<MediaRecorder | null>(null)
  const elapsed = useElapsed(rec)

  async function toggle() {
    setMicErr(null)
    if (rec) {
      mr.current?.stop()
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const r = new MediaRecorder(stream)
      const chunks: Blob[] = []
      r.ondataavailable = (e) => e.data.size && chunks.push(e.data)
      r.onstop = () => {
        stream.getTracks().forEach((t) => t.stop())
        setRec(false)
        p.onVoice(new Blob(chunks, { type: r.mimeType || 'audio/webm' }))
      }
      r.start()
      mr.current = r
      setRec(true)
    } catch {
      setMicErr('Microphone unavailable or permission denied.')
    }
  }

  const res = p.data?.result
  const pending = res?.status === 'pending_approval'
  const bubble = micErr ?? p.error ?? (res ? res.reply || res.message : null)
  const bad = !!(micErr || p.error || (res && ['rejected', 'failed', 'needs_clarification'].includes(res.status)))
  const state = rec ? 'rec' : p.busy ? 'busy' : 'idle'

  return (
    <section className="phone" aria-label="Phone">
      <div className="phone-body">
        <PhoneStatusBar />
        <div className="phone-scroll">
          <div className="phone-top">
          <header className="phone-head">
            <h2 className="phone-title"><Wordmark /></h2>
            <PhoneChips consent={p.consent} rev={p.rev} asking={asking} onReopen={() => setReopen(true)} />
          </header>
          {p.empty && (
            <div className="card empty" role="status">
              <strong>Set up your site first</strong>
              <p className="muted">No sites yet. Load the demo set, or add a site in the setup panel.</p>
              <button className="btn primary big" onClick={p.onDemo} disabled={p.busy}>Load demo data</button>
            </div>
          )}
          <LocationPermission asking={asking} note={p.locNote} busy={p.busy} onAllow={() => { setReopen(false); p.onAllow() }} onDecline={() => { setReopen(false); p.onDecline() }} />
          </div>
          <div className="mic-zone">
            <button
              className={`mic ${state}`}
              onClick={toggle}
              disabled={p.busy && !rec}
              aria-label={rec ? 'Stop recording' : 'Start recording'}
              aria-pressed={rec}
            >
              {rec ? <span className="sq" /> : p.busy ? <span className="spin" /> : <MicIcon />}
            </button>
            <div className="mic-hint" aria-live="polite">
              {rec ? <span className="rec-time">Recording {elapsed}</span> : p.busy ? 'Working on it...' : 'Tap to speak'}
            </div>
            <div className="mic-sub">{rec ? 'Tap again to stop' : p.busy ? '' : 'Say what arrived, was used or is needed'}</div>
          </div>

        <div className="phone-bottom">
        {bubble && (
          <div className={`bubble ${bad ? 'bad' : ''}`} role={bad ? 'alert' : 'status'} aria-live="polite">
            <p>{bubble}</p>
            {res?.request && <span className="raised-chip">Raised to manager</span>}
            {pending && (
              <div className="decide">
                <button className="round yes" onClick={() => p.onAct('approve')} disabled={p.busy} aria-label="Raise to manager" title="Raise to manager">
                  <svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7" /></svg>
                </button>
                <button className="round no" onClick={() => p.onAct('reject')} disabled={p.busy} aria-label="Cancel" title="Cancel">
                  <svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
                </button>
              </div>
            )}
          </div>
        )}
        {res?.attendance && <AttendanceCard a={res.attendance} />}
        {res && !res.attendance && SUMMARY.includes(res.command?.intent ?? '') && res.message && res.message !== bubble && (
          <p className="summary">{res.message}{res.reference ? ` (${res.reference})` : ''}</p>
        )}
        </div>
        </div>
      </div>
    </section>
  )
}

function MicIcon() {
  return (
    <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <rect x="9" y="2" width="6" height="12" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v4" />
    </svg>
  )
}
