import type { ActionRow, Insights, PurchaseRequest, AttendanceList, Health, Loc, Pipeline, Providers, Setup, StatusItem } from './types'

// Mock layer is only reachable when VITE_MOCK=1 (dead code otherwise, dropped by the bundler).
const mock = import.meta.env.VITE_MOCK === '1' ? () => import('./mock') : null

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch('/api' + path, init)
  const body = await r.json().catch(() => null)
  if (!r.ok) throw new Error((body && (body.detail || body.message)) || `HTTP ${r.status}`)
  return body as T
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: body === undefined ? undefined : JSON.stringify(body),
})

export const api = {
  health: (): Promise<Health> => (mock ? mock().then((m) => m.health()) : req('/health')),
  setup: (): Promise<Setup> => (mock ? mock().then((m) => m.setup()) : req('/setup')),
  providers: (): Promise<Providers> => (mock ? mock().then((m) => m.providers()) : req('/providers')),
  setProviders: (b: { stt?: string; llm?: string }): Promise<Providers> =>
    mock ? mock().then((m) => m.setProviders(b)) : req('/providers', json('POST', b)),
  addSite: (name: string) => (mock ? mock().then((m) => m.addSite(name)) : req('/sites', json('POST', { name }))),
  delSite: (name: string) =>
    mock ? mock().then((m) => m.delSite(name)) : req(`/sites/${encodeURIComponent(name)}`, json('DELETE')),
  addMaterial: (b: { site: string; name: string; unit: string; opening_stock: number }) =>
    mock ? mock().then((m) => m.addMaterial(b)) : req('/materials', json('POST', b)),
  delMaterial: (id: number | string) =>
    mock ? mock().then((m) => m.delMaterial(id)) : req(`/materials/${id}`, json('DELETE')),
  demo: () => (mock ? mock().then((m) => m.demo()) : req('/demo-data', json('POST'))),
  wipe: () => (mock ? mock().then((m) => m.wipe()) : req('/setup', json('DELETE'))),
  patchSite: (name: string, b: { lat: number | null; lng: number | null; radius_m: number | null }) =>
    mock ? mock().then((m) => m.patchSite(name, b)) : req(`/sites/${encodeURIComponent(name)}`, json('PATCH', b)),
  attendance: (): Promise<AttendanceList> => (mock ? mock().then((m) => m.attendance()) : req('/attendance')),
  actions: (): Promise<ActionRow[]> => (mock ? mock().then((m) => m.actionList()) : req('/actions')),
  purchaseRequests: (): Promise<PurchaseRequest[]> => (mock ? mock().then((m) => m.purchaseRequests()) : req('/purchase-requests')),
  delStatusItem: (id: number | string) =>
    mock ? mock().then((m) => m.delStatusItem(id)) : req(`/status-items/${id}`, json('DELETE')),
  delAttendance: (id: number | string) =>
    mock ? mock().then((m) => m.delAttendance(id)) : req(`/attendance/${id}`, json('DELETE')),
  insights: (): Promise<Insights> => (mock ? mock().then((m) => m.insights()) : req('/insights')),
  statusItems: (): Promise<StatusItem[]> => (mock ? mock().then((m) => m.statusItems()) : req('/status-items')),
  addCheckpoint: (name: string) =>
    mock ? mock().then((m) => m.addCheckpoint(name)) : req('/checkpoints', json('POST', { name })),
  delCheckpoint: (name: string) =>
    mock ? mock().then((m) => m.delCheckpoint(name)) : req(`/checkpoints/${encodeURIComponent(name)}`, json('DELETE')),
  voice: (blob: Blob, location?: Loc | null): Promise<Pipeline> => {
    if (mock) return mock().then((m) => m.voice(blob, location))
    const f = new FormData()
    f.append('audio', blob, 'voice.webm')
    if (location) f.append('location', JSON.stringify(location))
    return req('/voice', { method: 'POST', body: f })
  },
  text: (text: string, location?: Loc | null): Promise<Pipeline> =>
    mock ? mock().then((m) => m.text(text, location)) : req('/text', json('POST', location ? { text, location } : { text })),
  approve: (id: string): Promise<Pipeline> =>
    mock ? mock().then((m) => m.act(id, 'approve')) : req(`/actions/${id}/approve`, json('POST')),
  reject: (id: string): Promise<Pipeline> =>
    mock ? mock().then((m) => m.act(id, 'reject')) : req(`/actions/${id}/reject`, json('POST')),
  reset: (): Promise<unknown> => (mock ? mock().then((m) => m.reset()) : req('/reset', json('POST'))),
}
