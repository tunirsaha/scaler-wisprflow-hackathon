export const fmtTime = (ts?: string | null) => {
  // SQLite CURRENT_TIMESTAMP values ("YYYY-MM-DD HH:MM:SS") are UTC without a marker: mark them so they show in local time
  const d = ts ? new Date(/^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/.test(ts) ? ts.replace(' ', 'T') + 'Z' : ts) : null
  return d && !isNaN(+d) ? d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '-'
}

export const fmtDuration = (min?: number | null) => {
  if (min == null) return ''
  const m = Math.round(min)
  return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min`
}

export const fmtMetres = (m?: number | null) => (m == null ? '-' : m >= 1000 ? `${(m / 1000).toFixed(1)} km` : `${Math.round(m)} m`)

const UNIT_NAMES: Record<string, [string, string]> = { BAG: ['bag', 'bags'], TON: ['ton', 'tons'], KG: ['kg', 'kg'], NOS: ['piece', 'pieces'], LITRE: ['litre', 'litres'] }
export const fmtQty = (q: number, unit: string, dp = 2) => `${q >= 100 && dp < 2 ? Math.round(q) : Math.round(q * 10 ** dp) / 10 ** dp} ${(UNIT_NAMES[unit] ?? [unit.toLowerCase(), unit.toLowerCase()])[q === 1 ? 0 : 1]}`
