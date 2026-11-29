import { useState } from 'react'
import { buildSamples } from './Samples'

/** Text box and sample chips, shown only when speech input is unavailable. */
export default function TryBox({ busy, sites, onText }: { busy: boolean; sites: string[]; onText: (t: string) => void }) {
  const [text, setText] = useState('')
  return (
    <details className="card try">
      <summary>Try without a microphone</summary>
      <p className="muted">Speech input is not available (no key set), so type a message or pick a sample to demo the flow.</p>
      <form
        className="text-row"
        onSubmit={(e) => {
          e.preventDefault()
          if (text.trim()) { onText(text.trim()); setText('') }
        }}
      >
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a message" aria-label="Type a message" disabled={busy} />
        <button type="submit" className="btn primary" disabled={busy || !text.trim()} aria-label="Send text">Send</button>
      </form>
      <div className="chips" aria-label="Sample utterances">
        {buildSamples(sites).map((s) => (
          <button key={s.text} className="chip" disabled={busy} onClick={() => onText(s.text)} aria-label={`Send sample (${s.lang}): ${s.text}`}>
            <span className="lang">{s.lang}</span> {s.text}
          </button>
        ))}
      </div>
    </details>
  )
}
