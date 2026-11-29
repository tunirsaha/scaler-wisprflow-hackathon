import { useEffect, useState } from 'react'
import { api } from './api'
import type { Setup } from './types'
import { DemoSection, SitesSection, StockSection } from './SetupPanel'
import type { Go } from './SetupPanel'
import Attendance from './Attendance'
import Checklist, { Progress } from './Checklist'
import Insights from './Insights'
import { Activity, CurrentStock, Requisitions, ResetSection } from './MyData'

const TABS = ['Setup', 'My Data'] as const
type Tab = (typeof TABS)[number]
const SECTIONS: Record<Tab, string[]> = {
  Setup: ['Sites', 'Stock', 'Checklist', 'Demo data'],
  'My Data': ['Current stock', 'Requisitions', 'Attendance', 'Progress', 'Insights', 'Recent activity', 'Reset transactions'],
}
const KEY = 'nvk.menu2'
interface Saved { tab: Tab; open: Record<Tab, string | null> }

function load(): Saved {
  const d: Saved = { tab: 'Setup', open: { Setup: 'Sites', 'My Data': 'Current stock' } }
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? 'null')
    if (v && TABS.includes(v.tab)) {
      d.tab = v.tab
      for (const t of TABS) if (v.open?.[t] === null || SECTIONS[t].includes(v.open?.[t])) d.open[t] = v.open[t]
    }
  } catch { /* storage blocked or bad JSON */ }
  return d
}

export default function LeftPanel(p: { setup: Setup | null; busy: boolean; rev: number; onChange: () => void; onClear: () => void }) {
  const [st, setSt] = useState<Saved>(load)
  const [err, setErr] = useState<string | null>(null)
  const [reqCount, setReqCount] = useState<number | undefined>()
  useEffect(() => { api.purchaseRequests().then((r) => setReqCount(r.length)).catch(() => setReqCount(undefined)) }, [p.rev])
  const sites = p.setup?.sites ?? []
  const materials = sites.reduce((n, s) => n + s.materials.length, 0)
  const counts: Record<string, number | undefined> = p.setup
    ? { Sites: sites.length, Stock: materials, Checklist: p.setup.checkpoints?.length ?? 0, 'Current stock': materials, Requisitions: reqCount }
    : {}

  function save(next: Saved) {
    setSt(next)
    setErr(null)
    try { localStorage.setItem(KEY, JSON.stringify(next)) } catch { /* storage blocked */ }
  }
  const toggle = (sec: string) => save({ ...st, open: { ...st.open, [st.tab]: st.open[st.tab] === sec ? null : sec } })
  // every setup call: show error inline, refresh either way
  const go: Go = async (fn, after) => {
    setErr(null)
    try { await fn(); after?.() } catch (e) { setErr(e instanceof Error ? e.message : 'Request failed') }
    p.onChange()
  }

  const body: Record<string, React.ReactNode> = {
    Sites: <SitesSection sites={sites} go={go} />,
    Stock: <StockSection sites={sites} units={p.setup?.units ?? []} go={go} />,
    Checklist: <Checklist rev={p.rev} onChange={p.onChange} />,
    'Demo data': <DemoSection hasSites={!!sites.length} busy={p.busy} go={go} onClear={p.onClear} />,
    'Current stock': <CurrentStock sites={sites} />,
    Attendance: <Attendance rev={p.rev} site={sites[0]?.name} onChange={p.onChange} />,
    Progress: <Progress rev={p.rev} site={sites[0]?.name} onChange={p.onChange} />,
    Requisitions: <Requisitions rev={p.rev} />,
    Insights: <Insights rev={p.rev} />,
    'Recent activity': <Activity rev={p.rev} />,
    'Reset transactions': <ResetSection busy={p.busy} go={go} onClear={p.onClear} />,
  }
  const slug = (s: string) => s.replace(/\W+/g, '-').toLowerCase()

  return (
    <nav className="menu" aria-label="Control menu">
      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t} role="tab" id={`tab-${slug(t)}`} aria-selected={st.tab === t} aria-controls="menu-panel" className={`tab ${st.tab === t ? 'on' : ''}`} onClick={() => save({ ...st, tab: t })}>{t}</button>
        ))}
      </div>
      <ul id="menu-panel" role="tabpanel" aria-labelledby={`tab-${slug(st.tab)}`}>
        {SECTIONS[st.tab].map((i) => {
          const on = st.open[st.tab] === i
          return (
            <li key={i} className={on ? 'on' : ''}>
              <button className="menu-row" aria-expanded={on} aria-controls={`menu-${slug(i)}`} onClick={() => toggle(i)}>
                <span className="menu-name">{i}</span>
                {counts[i] != null && <span className="menu-count">{counts[i]}</span>}
                <svg className="menu-chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>
              </button>
              {on && (
                <div className="menu-body stack" id={`menu-${slug(i)}`}>
                  {err && <div className="err" role="alert">{err}</div>}
                  {body[i]}
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
