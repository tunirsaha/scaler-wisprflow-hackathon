import { useEffect, useState } from 'react'

const hhmm = () => new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })

/** Decorative phone status bar: signal and network left, live clock centre, battery right. */
export default function PhoneStatusBar() {
  const [now, setNow] = useState(hhmm)
  useEffect(() => {
    const i = setInterval(() => setNow(hhmm()), 15000)
    return () => clearInterval(i)
  }, [])
  return (
    <div className="statusbar" aria-hidden="true">
      <span className="sb-left">
        <svg width="18" height="12" viewBox="0 0 18 12" fill="currentColor"><rect x="0" y="8" width="3" height="4" rx="1" /><rect x="5" y="5.5" width="3" height="6.5" rx="1" /><rect x="10" y="3" width="3" height="9" rx="1" /><rect x="15" y="0" width="3" height="12" rx="1" /></svg>
        <span>5G</span>
      </span>
      <span className="sb-clock">{now}</span>
      <span className="sb-right">
        <svg width="27" height="13" viewBox="0 0 27 13" fill="none"><rect x=".75" y=".75" width="22" height="11.5" rx="3.5" stroke="currentColor" strokeOpacity=".5" strokeWidth="1.5" /><rect x="2.5" y="2.5" width="14.5" height="8" rx="2" fill="currentColor" /><path d="M25 4.5v4c.9-.3 1.5-1.1 1.5-2s-.6-1.7-1.5-2z" fill="currentColor" fillOpacity=".5" /></svg>
      </span>
    </div>
  )
}
