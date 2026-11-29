import { useState } from 'react'
import type { Pipeline, Stage, Status } from './types'
import Badge from './Badge'
import TryBox from './TryBox'

const STAGE_IDS: [string, string][] = [
  ['audio', 'Audio capture'],
  ['speech', 'Speech understanding'],
  ['extract', 'AI extraction'],
  ['validate', 'Validation'],
  ['workflow', 'Workflow engine'],
  ['connector', 'ERP connector'],
]

/** Merge response stages with the fixed six so every node always renders. */
function normalize(d: Pipeline | null): Stage[] {
  return STAGE_IDS.map(([id, name]) => d?.stages.find((s) => s.id === id) ?? { id, name, status: 'waiting' as Status })
}

const rec = (v: unknown): Record<string, unknown> => (v && typeof v === 'object' ? (v as Record<string, unknown>) : {})
const str = (v: unknown) => (typeof v === 'string' || typeof v === 'number' ? String(v) : '')

/** One line describing what a stage produced, or '' when nothing useful is available. */
function summarize(s: Stage): string {
  const o = rec(s.output)
  if (s.note && ['skipped', 'failed'].includes(s.status)) return s.note
  switch (s.id) {
    case 'audio': return o.bytes ? `${Math.max(1, Math.round(Number(o.bytes) / 1024))} KB of audio captured` : ''
    case 'speech': return o.text ? `"${str(o.text)}"${o.language ? ` (${str(o.language)})` : ''}` : ''
    case 'extract': {
      const bits = [str(o.intent), str(o.quantity) && `${str(o.quantity)}${o.unit ? ' ' + str(o.unit) : ''}`, str(o.material), str(o.site || o.task)].filter(Boolean)
      return bits.join(' / ')
    }
    case 'validate': {
      const msgs = Array.isArray(o.messages) ? o.messages : []
      if (msgs.length) return str(msgs[0])
      if (o.location_status) return `${str(o.location_status)}${o.distance_m != null ? `, ${str(o.distance_m)} m` : ''}`
      if (o.message) return str(o.message)
      return o.ok === true ? 'All checks passed' : o.ok === false ? 'Checks failed' : ''
    }
    case 'workflow': {
      const k = Object.keys(o)
      if (o.needs_approval === true) return 'Approval needed'
      if (o.needs_approval === false) return 'No approval needed'
      return k.length ? str(o.action || o.status || o.decision) : ''
    }
    case 'connector': return o.reference ? `Reference ${str(o.reference)}` : ''
    default: return ''
  }
}

function Node({ s, i, status, revealed, mark, open, onToggle }: {
  s: Stage; i: number; status: Status; revealed: boolean; mark: string | null; open: boolean; onToggle: () => void
}) {
  const line = revealed ? summarize(s) : ''
  return (
    <div className={`node st-${status} ${mark ? 'marked' : ''} ${open ? 'sel' : ''}`}>
      <button className="node-btn" onClick={onToggle} aria-expanded={open} aria-label={`Step ${i + 1}, ${s.name}: ${status}${mark ? `. ${mark}` : ''}. Inspect input and output`}>
        <span className="num" aria-hidden="true">{i + 1}</span>
        <span className="node-main">
          <span className="node-top">
            <span className="stage-name">{s.name}</span>
            <Badge status={status} />
            {mark && <span className={`mark ${status === 'failed' ? 'bad' : ''}`}>{mark}</span>}
          </span>
          <span className="stage-meta">
            <span>{revealed && s.provider ? s.provider : '-'}</span>
            <span>{revealed && s.ms != null ? `${s.ms} ms` : '- ms'}</span>
          </span>
          {line && <span className="node-sum">{line}</span>}
        </span>
        <span className="chev" aria-hidden="true">{open ? '−' : '+'}</span>
      </button>
      {open && (
        <div className="inspect">
          {s.note && <p className="note">{s.note}</p>}
          <div className="cols">
            <div><h3>Input</h3><pre>{JSON.stringify(s.input ?? {}, null, 2)}</pre></div>
            <div><h3>Output</h3><pre>{JSON.stringify(s.output ?? {}, null, 2)}</pre></div>
          </div>
        </div>
      )}
    </div>
  )
}

export default function Workflow({ data, busy, shown, onText, sites, noMic }: {
  data: Pipeline | null; busy: boolean; shown: number; onText: (t: string) => void; sites: string[]; noMic: boolean
}) {
  const [sel, setSel] = useState<string | null>(null)
  const stages = normalize(data)
  const done = !!data && shown >= stages.length
  const res = data?.result
  const failIdx = stages.findIndex((s) => s.status === 'failed')
  const lastIdx = stages.reduce((n, s, i) => (['waiting', 'skipped'].includes(s.status) ? n : i), -1)
  const markIdx = !data ? -1 : failIdx >= 0 ? failIdx : lastIdx

  return (
    <section className="pipeline" aria-label="Workflow">
      <h2>Workflow</h2>
      {noMic && <TryBox busy={busy} sites={sites} onText={onText} />}
      <ol className="flow">
        {stages.map((s, i) => {
          const revealed = !data || i < shown
          const status: Status = busy && !data ? 'waiting' : revealed ? s.status : i === shown ? 'processing' : 'waiting'
          const mark = done && i === markIdx ? (status === 'failed' ? 'Failed here' : 'Flow ended here') : null
          return (
            <li key={s.id} className="flow-item">
              {i > 0 && <span className={`conn ${data && i <= shown ? 'run' : ''}`} aria-hidden="true" />}
              <Node s={s} i={i} status={status} revealed={revealed} mark={mark} open={sel === s.id} onToggle={() => setSel(sel === s.id ? null : s.id)} />
            </li>
          )
        })}
        <li className="flow-item">
          <span className={`conn ${done ? 'run' : ''}`} aria-hidden="true" />
          <div className={`card final ${done && res ? `fin-${res.status}` : ''}`}>
            <div className="card-head">
              <strong>Transaction result</strong>
              {done && res && <Badge status={res.status.replace('_', ' ')} />}
              {done && res?.simulated && <span className="badge b-simulated">simulated</span>}
            </div>
            {done && res ? (
              <>
                <p className="msg">{res.message}</p>
                {res.reply != null && (
                  <p className="reply-line">
                    {res.reply} <span className="badge b-waiting">reply: {res.reply_provider ?? 'none'}{res.reply_ms != null ? `, ${res.reply_ms} ms` : ''}</span>
                  </p>
                )}
                <p className="muted">
                  {res.reference ? `Reference ${res.reference}. ` : ''}
                  Flow ended at: {stages[markIdx]?.name ?? 'n/a'}
                </p>
              </>
            ) : (
              <p className="muted">{busy ? 'Processing...' : data ? 'Running stages...' : 'Waiting for input'}</p>
            )}
          </div>
        </li>
      </ol>
    </section>
  )
}
