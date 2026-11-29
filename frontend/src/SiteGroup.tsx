import { useState, type ReactNode } from 'react'

const key = (section: string, name: string) => `bo:site-open:${section}:${name}`
const read = (k: string): boolean | null => { try { const v = localStorage.getItem(k); return v === '1' ? true : v === '0' ? false : null } catch { return null } }

/** Collapsible per-site block. Collapsed shows only the header (name, count, chevron). */
export function SiteGroup({ section, name, count, first, children }: { section: string; name: string; count: number; first: boolean; children: ReactNode }) {
  const k = key(section, name)
  const [open, setOpen] = useState(() => read(k) ?? first)
  const id = `grp-${section}-${name}`.replace(/\W+/g, '-').toLowerCase()
  const toggle = () => { const n = !open; setOpen(n); try { localStorage.setItem(k, n ? '1' : '0') } catch { /* storage blocked: state stays in memory */ } }
  return (
    <section className={`group ${open ? 'on' : ''}`} aria-label={`${section} at ${name}`}>
      <h3 className="group-h">
        <button className="group-btn" aria-expanded={open} aria-controls={id} onClick={toggle}>
          <span className="menu-name">{name}</span>
          <span className="menu-count">{count}</span>
          <svg className="menu-chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>
        </button>
      </h3>
      <div id={id} className="group-body" hidden={!open}>{children}</div>
    </section>
  )
}
