import Wordmark from './Wordmark'
import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import type { Health, Mode, Providers } from './types'

export function modeLabel(m?: Mode): { text: string; cls: string } {
  const v = m?.mode ?? 'unknown'
  if (v === 'live') return { text: 'live', cls: 'success' }
  if (v === 'simulated' || v === 'webhook') return { text: v === 'webhook' ? 'live (webhook)' : 'simulated', cls: v === 'webhook' ? 'success' : 'simulated' }
  if (v === 'key not set' || v === 'none') return { text: 'key not set', cls: 'warning' }
  return { text: v, cls: 'waiting' }
}

export default function StatusStrip({ health, err, onHealth }: { health: Health | null; err: boolean; onHealth: () => void }) {
  const [prov, setProv] = useState<Providers | null>(null)
  const [saving, setSaving] = useState(false)
  const [pErr, setPErr] = useState<string | null>(null)
  const loadProviders = useCallback(() => api.providers().then(setProv).catch(() => {}), [])
  useEffect(() => { loadProviders() }, [loadProviders])

  async function pick(kind: 'stt' | 'llm', id: string) {
    setSaving(true)
    setPErr(null)
    try {
      await api.setProviders({ [kind]: id })
    } catch (e) {
      setPErr(e instanceof Error ? e.message : 'Could not switch provider')
    } finally {
      setSaving(false)
      loadProviders()
      onHealth()
    }
  }

  const rows: [kind: 'stt' | 'llm', name: string, mode: Mode | undefined][] = [
    ['stt', 'STT', health?.stt],
    ['llm', 'LLM', health?.llm],
  ]
  return (
    <header className="strip">
      <Wordmark />
      <span className="brand-tag">India Runs on Voice</span>
      <div className="strip-items" role="status" aria-label="Service status">
        {err && <span className="badge b-failed">backend unreachable</span>}
        {!err &&
          rows.map(([kind, name, m]) => {
            const l = modeLabel(m)
            const group = prov?.[kind]
            return (
              <span key={kind} className="strip-item">
                <label>
                  {name}{' '}
                  <select
                    value={group?.selected ?? m?.provider ?? ''}
                    disabled={!group || saving}
                    onChange={(e) => pick(kind, e.target.value)}
                    aria-label={`${name} provider`}
                  >
                    {group ? (
                      group.options.map((o) => (
                        <option key={o.id} value={o.id} disabled={!o.available}>
                          {o.available ? o.label : `${o.label} (${o.reason})`}
                        </option>
                      ))
                    ) : (
                      <option value={m?.provider ?? ''}>{m?.provider ?? '...'}</option>
                    )}
                  </select>
                </label>{' '}
                <span className={`badge b-${l.cls}`}>{l.text}</span>
              </span>
            )
          })}
        {!err && (
          <span className="strip-item">
            Connector <span className={`badge b-${modeLabel(health?.connector).cls}`}>{modeLabel(health?.connector).text}</span>
          </span>
        )}
        {pErr && <span className="strip-err" role="alert">{pErr}</span>}
      </div>
    </header>
  )
}
