// Dev-only mock of the backend API. Imported only when VITE_MOCK=1.
import type { ActionRow, Insights, PurchaseRequest, AttendanceList, AttendanceRecord, AttendanceResult, Command, Health, Loc, Pipeline, Providers, Setup, Stage, StatusItem } from './types'

const UNITS = [
  { code: 'BAG', dimension: 'count-bag' }, { code: 'NOS', dimension: 'count' }, { code: 'KG', dimension: 'mass' },
  { code: 'TON', dimension: 'mass' }, { code: 'LITRE', dimension: 'volume' },
]
const KG: Record<string, number> = { KG: 1, TON: 1000 }
interface M { id: number; site: string; name: string; unit: string; opening: number; stock: number; used: boolean }
let sites: string[] = []
const siteLoc: Record<string, { lat: number | null; lng: number | null; radius_m: number | null }> = {}
let records: AttendanceRecord[] = []
let work: StatusItem[] = []
let prs: PurchaseRequest[] = []
let rid = 1
let cps: string[] = []
const STANDARD = ['Excavation', 'Foundation', 'Column work', 'Slab work', 'Brickwork', 'Plastering', 'Electrical', 'Plumbing', 'Painting', 'Handover']
let curLoc: Loc | null = null
let mats: M[] = []
let nid = 1
const actions = new Map<string, Pipeline>()
let n = 0
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms))
const fail = (msg: string) => { throw new Error(msg) }

const PROVIDERS: Providers = {
  stt: {
    selected: 'sarvam',
    options: [
      { id: 'sarvam', label: 'Sarvam saaras:v4', available: true, reason: null },
      { id: 'wispr', label: 'Wispr Flow', available: false, reason: 'key not set' },
    ],
  },
  llm: {
    selected: 'openai',
    options: [
      { id: 'openai', label: 'OpenAI', available: true, reason: null },
      { id: 'anthropic', label: 'Anthropic', available: false, reason: 'key not set' },
      { id: 'local', label: 'Local small model', available: false, reason: 'LLM_BASE_URL not set' },
      { id: 'rules', label: 'Rules (simulated, no AI)', available: true, reason: null },
    ],
  },
}
const selectedMode = (g: Providers['stt']) => {
  const o = g.options.find((x) => x.id === g.selected)!
  return { provider: o.id, mode: o.available ? (o.id === 'rules' ? 'simulated' : 'live') : o.reason ?? 'unknown' }
}

export const health = async (): Promise<Health> => ({
  // ?nomic=1 simulates a no-key start so the text box shows
  stt: location.search.includes('nomic') ? { provider: 'sarvam', mode: 'key not set' } : selectedMode(PROVIDERS.stt),
  llm: selectedMode(PROVIDERS.llm),
  connector: { mode: 'simulated' },
  db: 'ok',
})

export const providers = async (): Promise<Providers> => structuredClone(PROVIDERS)
export const setProviders = async (b: { stt?: string; llm?: string }): Promise<Providers> => {
  for (const kind of ['stt', 'llm'] as const) {
    const id = b[kind]
    if (id === undefined) continue
    const o = PROVIDERS[kind].options.find((x) => x.id === id)
    if (!o) fail(`Unknown ${kind} provider '${id}'`)
    if (!o!.available) fail(`${o!.label} is not available: ${o!.reason}`)
    PROVIDERS[kind].selected = id
  }
  return structuredClone(PROVIDERS)
}

export const setup = async (): Promise<Setup> => ({
  units: UNITS,
  checkpoints: [...cps],
  sites: sites.map((s) => ({
    name: s,
    ...(siteLoc[s] ?? { lat: null, lng: null, radius_m: null }),
    materials: mats.filter((m) => m.site === s).map((m) => ({ id: m.id, name: m.name, unit: m.unit, opening_stock: m.opening, stock: m.stock })),
  })),
})
export const addSite = async (name: string) => {
  name = name.trim()
  if (!name) fail('Site name required')
  if (sites.includes(name)) fail(`Site '${name}' already exists`)
  sites.push(name)
  siteLoc[name] = { lat: null, lng: null, radius_m: null }
  return { name }
}
export const delSite = async (name: string) => {
  if (mats.some((m) => m.site === name && m.used)) fail(`Site '${name}' has ledger entries and cannot be deleted`)
  sites = sites.filter((s) => s !== name)
  mats = mats.filter((m) => m.site !== name)
  return { ok: true }
}
export const patchSite = async (name: string, b: { lat: number | null; lng: number | null; radius_m: number | null }) => {
  if (!sites.includes(name)) fail(`Unknown site '${name}'`)
  if (b.lat != null && !(b.lat >= -90 && b.lat <= 90)) fail('lat must be between -90 and 90')
  if (b.lng != null && !(b.lng >= -180 && b.lng <= 180)) fail('lng must be between -180 and 180')
  if (b.radius_m != null && !(b.radius_m > 0)) fail('radius_m must be above 0')
  siteLoc[name] = { ...b }
  return { ok: true }
}
export const attendance = async (): Promise<AttendanceList> => {
  const open = records.filter((x) => x.kind === 'in' && !records.some((o) => o.kind === 'out' && o.site === x.site && o.person === x.person && +new Date(o.ts) >= +new Date(x.ts)))
  return { on_site: open.map((x) => ({ site: x.site, person: x.person, headcount: x.headcount ?? 1, since: x.ts })), recent: records.slice(-20).reverse() }
}
export const actionList = async (): Promise<ActionRow[]> =>
  [...actions.values()].reverse().map((p) => ({
    id: p.action_id, utterance: transcript(p), intent: p.result.command?.intent ?? null,
    status: p.result.status, message: p.result.message ?? null, created_at: new Date().toISOString(),
  }))
export const statusItems = async (): Promise<StatusItem[]> =>
  work.map((w) => ({ ...w, known: cps.some((c) => c.toLowerCase() === w.task.toLowerCase()) }))
export const purchaseRequests = async (): Promise<PurchaseRequest[]> => structuredClone(prs)
export const delStatusItem = async (id: number | string) => {
  if (!work.some((w) => w.id === Number(id))) fail('Unknown work item')
  work = work.filter((w) => w.id !== Number(id))
  return { ok: true }
}
export const delAttendance = async (id: number | string) => {
  if (!records.some((r) => r.id === Number(id))) fail('Unknown attendance record')
  records = records.filter((r) => r.id !== Number(id))
  return { ok: true }
}
export const addCheckpoint = async (name: string) => {
  name = name.trim()
  if (!name || name.length > 40) fail('Checkpoint name must be 1-40 characters')
  if (cps.some((c) => c.toLowerCase() === name.toLowerCase())) fail(`Checkpoint '${name}' already exists`)
  cps.push(name)
  return { name }
}
export const delCheckpoint = async (name: string) => {
  if (work.some((w) => w.task === name)) fail(`Checkpoint '${name}' is used by a work item and cannot be deleted`)
  cps = cps.filter((c) => c !== name)
  return { ok: true }
}
export const addMaterial = async (b: { site: string; name: string; unit: string; opening_stock: number }) => {
  if (mats.some((m) => m.site === b.site && m.name.toLowerCase() === b.name.toLowerCase())) fail(`'${b.name}' already exists at ${b.site}`)
  mats.push({ id: nid++, site: b.site, name: b.name, unit: b.unit, opening: b.opening_stock, stock: b.opening_stock, used: false })
  return { ok: true }
}
export const delMaterial = async (id: number | string) => {
  if (mats.find((m) => m.id === Number(id))?.used) fail('Material has ledger entries and cannot be deleted')
  mats = mats.filter((m) => m.id !== Number(id))
  return { ok: true }
}
export const demo = async () => {
  const d: [string, string, string, number][] = [
    ['Tower A', 'Cement', 'BAG', 8], ['Tower A', 'Steel', 'TON', 2], ['Tower A', 'Sand', 'TON', 5], ['Tower A', 'Bricks', 'NOS', 4000],
  ]
  for (const [s, name, unit, q] of d) {
    if (!sites.includes(s)) sites.push(s)
    siteLoc[s] ??= { lat: 12.9716, lng: 77.5946, radius_m: 150 } // fixed demo coordinate
    if (!mats.some((m) => m.site === s && m.name === name)) mats.push({ id: nid++, site: s, name, unit, opening: q, stock: q, used: false })
  }
  for (const c of STANDARD) if (!cps.some((x) => x.toLowerCase() === c.toLowerCase())) cps.push(c)
  return { ok: true }
}
export const reset = async () => {
  mats.forEach((m) => { m.stock = m.opening; m.used = false })
  actions.clear()
  records = []
  work = []
  prs = []
  return { ok: true }
}
export const wipe = async () => { sites = []; mats = []; records = []; work = []; prs = []; cps = []; actions.clear(); return { ok: true } }

const BN = '০১২৩৪৫৬৭৮৯'
const MAT_ALIAS: [RegExp, string][] = [[/cement|सीमेंट|সিমেন্ট/i, 'Cement'], [/steel|स्टील|স্টিল/i, 'Steel'], [/sand|रेत|বালি/i, 'Sand'], [/brick|ईंट|ইট/i, 'Bricks'], [/paint|पेंट|রং/i, 'Paint']]
const SITE_RE = /(?:tower|टॉवर|टावर|টাওয়ার)\s*([a-dএ-ঘअ-ड]|এ|বি|সি|ডি|ए|बी|सी|डी)/i
const LETTER: Record<string, string> = { এ: 'A', বি: 'B', সি: 'C', ডি: 'D', ए: 'A', बी: 'B', सी: 'C', डी: 'D' }
const UNIT_RE: [RegExp, string][] = [[/bag|बोरी|বস্তা/i, 'BAG'], [/\bkg\b|किलो|কেজি/i, 'KG'], [/ton|टन|টন/i, 'TON'], [/litre|liter|लीटर|লিটার/i, 'LITRE'], [/bricks?|nos|ईंट|ইট/i, 'NOS']]

function parse(t: string): Command {
  const towers = [...t.matchAll(new RegExp(SITE_RE.source, 'gi'))].map((x) => 'Tower ' + (LETTER[x[1]] ?? x[1].toUpperCase()))
  const pct = t.match(/(\d+(?:\.\d+)?)\s*(?:%|percent)/i)
  const base = { confidence: 0.9, evidence: t, site: towers[0] ?? (sites.length === 1 ? sites[0] : null) }
  if (/check(?:ing|ed)?[\s-]*out|checkout/i.test(t)) return { ...base, intent: 'ATTENDANCE_OUT' }
  if (/check(?:ing|ed)?[\s-]*in\b|checkin/i.test(t)) return { ...base, intent: 'ATTENDANCE_IN' }
  if (/\b(?:move|transfer)\b/i.test(t) && towers.length > 1) {
    const q = t.match(/\d+/)
    return { ...base, intent: 'MATERIAL_TRANSFER', to_site: towers[1], material: MAT_ALIAS.find(([x]) => x.test(t))?.[1] ?? null, quantity: q ? Number(q[0]) : null, unit: UNIT_RE.find(([x]) => x.test(t))?.[1] ?? null }
  }
  if (/status/i.test(t) || pct) {
    const task = t.match(/^(.*?)\s+(?:at|in)\s+tower/i)?.[1]?.trim()
    const upd = !!pct && !/what|how/i.test(t)
    return { ...base, intent: upd ? 'STATUS_UPDATE' : 'STATUS_QUERY', task: upd ? task || null : null, percent: upd ? Number(pct![1]) : null }
  }
  const q = /stock|कितना|কত|how much/i.test(t)
  const buy = /need|चाहिए|দরকার|purchase/i.test(t)
  const out = /issue|used|निकाल|খরচ/i.test(t)
  const sm = t.match(SITE_RE)
  const site = sm ? 'Tower ' + (LETTER[sm[1]] ?? sm[1].toUpperCase()) : sites.length === 1 ? sites[0] : null
  const material = MAT_ALIAS.find(([r]) => r.test(t))?.[1] ?? null
  const m = t.match(/[\d০-৯]+/)
  const quantity = m && !q ? Number([...m[0]].map((c) => (BN.includes(c) ? BN.indexOf(c) : c)).join('')) : null
  const unit = UNIT_RE.find(([r]) => r.test(t))?.[1] ?? null
  return { intent: q ? 'STOCK_QUERY' : buy ? 'PURCHASE_REQUEST' : out ? 'MATERIAL_ISSUE' : 'MATERIAL_RECEIPT', site, material, quantity, unit, confidence: 0.9, evidence: t }
}

// Mock reply: Hindi/Bengali by script, else the English message (provider 'none').
const HI: Record<string, string> = { completed: 'हो गया! ', answered: 'ज़रूर। ', pending_approval: 'आपकी मंज़ूरी चाहिए। ', rejected: 'माफ़ कीजिए, यह नहीं हो सका। ', needs_clarification: 'कृपया बताइए। ', failed: 'कुछ गड़बड़ हुई। ' }
const BNP: Record<string, string> = { completed: 'হয়ে গেছে! ', answered: 'অবশ্যই। ', pending_approval: 'আপনার অনুমোদন দরকার। ', rejected: 'দুঃখিত, এটা হয়নি। ', needs_clarification: 'দয়া করে বলুন। ', failed: 'কিছু ভুল হয়েছে। ' }
function withReply(p: Pipeline, utterance: string): Pipeline {
  const r = p.result
  const pre = /[\u0900-\u097F]/.test(utterance) ? HI : /[\u0980-\u09FF]/.test(utterance) ? BNP : null
  return { ...p, result: { ...r, reply: (pre ? pre[r.status] : '') + (r.message ?? ''), reply_provider: pre ? 'mock' : 'none', reply_ms: pre ? 120 : 0 } }
}

type Done = (status: Pipeline['result']['status'], message: string, extra?: Partial<Pipeline['result']>) => Pipeline
type Stop = (status: 'rejected' | 'needs_clarification', message: string) => Pipeline
const hhmm = (ts: string) => new Date(ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
const NAMES: Record<string, string> = { BAG: 'bags', TON: 'tons', KG: 'kg', NOS: 'pieces', LITRE: 'litres' }
function finish(stages: Stage[], ref: string) { stages[5] = { ...stages[5], status: 'simulated', ms: 9, output: { reference: ref } } }

function haversine(a: number, b: number, c: number, d: number) {
  const R = 6371000, rad = Math.PI / 180
  const h = Math.sin(((c - a) * rad) / 2) ** 2 + Math.cos(a * rad) * Math.cos(c * rad) * Math.sin(((d - b) * rad) / 2) ** 2
  return 2 * R * Math.asin(Math.sqrt(h))
}

function attend(cmd: Command, stages: Stage[], done: Done, stop: Stop): Pipeline {
  const kind = cmd.intent === 'ATTENDANCE_IN' ? 'in' : 'out'
  const site = cmd.site!, person = cmd.person || 'You'
  const open = [...records].reverse().find((x) => x.site === site && x.person === person)
  const isOpen = open?.kind === 'in'
  if (kind === 'in' && isOpen) { stages[3].status = 'warning'; stages[4].status = 'skipped'; stages[5].status = 'skipped'; return done('warning', `Already checked in at ${site} since ${hhmm(open!.ts)}.`, { simulated: false }) }
  if (kind === 'out' && !isOpen) return stop('rejected', `No open check-in for ${person} at ${site}.`)
  const sl = siteLoc[site]
  const hasSite = sl?.lat != null && sl?.lng != null
  const loc = curLoc
  const radius = sl?.radius_m ?? 100
  let a: AttendanceResult = { kind, site, person, ts: new Date().toISOString(), location_status: 'not captured', radius_m: radius, site_lat: sl?.lat ?? null, site_lng: sl?.lng ?? null }
  const msgs: string[] = []
  if (loc && !hasSite) a.location_status = 'site has no location'
  else if (loc) {
    const d = Math.round(haversine(sl.lat!, sl.lng!, loc.lat, loc.lng))
    a = { ...a, lat: loc.lat, lng: loc.lng, distance_m: d, within_radius: d <= radius, location_status: d <= radius ? 'inside site' : 'outside site' }
  }
  if (loc) msgs.push('Location captured on the phone, not verified.')
  if (kind === 'out') a.duration_min = (+new Date(a.ts) - +new Date(open!.ts)) / 60000
  records.push({ ...a, id: rid++, headcount: cmd.headcount ?? 1 })
  stages[3].output = { ok: true, location_status: a.location_status, distance_m: a.distance_m ?? null, radius_m: radius, within_radius: a.within_radius ?? null }
  const ref = 'ATT-' + (1000 + records.length)
  finish(stages, ref)
  const where = a.distance_m != null ? ` (${a.distance_m} m from site, ${a.location_status})` : ' (location not captured)'
  return done('completed', `${person === 'You' ? 'You are' : person + ' is'} checked ${kind} ${kind === 'in' ? 'at' : 'from'} ${site} at ${hhmm(a.ts)}${where}.`, { reference: ref, attendance: a, validation: { ok: true, messages: msgs } })
}

function status(cmd: Command, stages: Stage[], done: Done, stop: Stop): Pipeline {
  const site = cmd.site!
  stages[4].status = 'skipped'
  if (!cps.length) return stop('rejected', 'No work checkpoints set up yet. Add them in setup or load demo data.')
  const task = cmd.task ? cps.find((c) => c.toLowerCase() === cmd.task!.toLowerCase()) : undefined
  if (cmd.task && !task) return stop('rejected', `Unknown work item '${cmd.task}'. Known: ${cps.join(', ')}`)
  if (cmd.intent === 'STATUS_QUERY') {
    stages[5].status = 'skipped'
    const items = work.filter((w) => w.site === site && (!task || w.task === task))
    return done('answered', items.length ? items.map((w) => `${w.task} at ${site} is ${w.percent}% done.`).join(' ') : `No work items recorded at ${site}.`, { simulated: false })
  }
  if (!task) { stages[4].status = 'skipped'; return stop('needs_clarification', `Which work item? ${cps.join(' / ')}`) }
  if (cmd.percent == null) { stages[4].status = 'skipped'; return stop('needs_clarification', 'How many percent done?') }
  if (!(cmd.percent >= 0 && cmd.percent <= 100)) return stop('rejected', 'Percent must be between 0 and 100.')
  stages[4].status = 'success'
  const cur = work.find((w) => w.site === site && w.task === task)
  if (cur && cmd.percent < cur.percent) return stop('rejected', `${task} at ${site} already ${cur.percent}%. Progress cannot go down; delete entry if was wrong.`)
  if (cur && cmd.percent === cur.percent) { stages[5].status = 'skipped'; return done('warning', `${task} at ${site} already ${cur.percent}%.`, { simulated: false }) }
  const was = cur?.percent
  if (cur) { cur.percent = cmd.percent; cur.updated_at = new Date().toISOString() }
  else work.push({ id: rid++, site, task, percent: cmd.percent, note: null, updated_at: new Date().toISOString(), known: true })
  const ref = 'STS-' + (1000 + work.length)
  finish(stages, ref)
  return done('completed', `${task} at ${site} is now ${cmd.percent}% done${was != null ? ` (was ${was}%)` : ''}.`, { reference: ref })
}

function transfer(cmd: Command, stages: Stage[], done: Done, stop: Stop): Pipeline {
  const { site, to_site: to, material, quantity } = cmd
  if (!to || !material || !(quantity && quantity > 0)) return stop('needs_clarification', 'Which material, how many, and to which site?')
  if (!sites.includes(to)) return stop('rejected', `Unknown site '${to}'. Known sites: ${sites.join(', ')}.`)
  if (to === site) return stop('rejected', 'Source and destination site are the same.')
  const src = mats.find((m) => m.site === site && m.name === material)
  const dst = mats.find((m) => m.site === to && m.name === material)
  if (!src || !dst) return stop('rejected', `'${material}' is not set up at ${!src ? site : to}. Add it in setup.`)
  const spoken = cmd.unit ?? src.unit
  const conv = (q: number, from: string, into: string) => (from === into ? q : from in KG && into in KG ? (q * KG[from]) / KG[into] : NaN)
  const out = conv(quantity, spoken, src.unit), inn = conv(quantity, spoken, dst.unit)
  if (isNaN(out) || isNaN(inn)) return stop('rejected', `Unit mismatch for ${material.toLowerCase()}.`)
  if (src.stock < out) return stop('rejected', `Not enough ${material} at ${site}: ${src.stock} ${src.unit} available, ${out} ${src.unit} requested.`)
  src.stock -= out; dst.stock += inn; src.used = dst.used = true
  const ref = 'TRF-' + (1000 + n)
  finish(stages, ref)
  stages[3].output = { ok: true, available: src.stock + out, requested: out }
  return done('completed', `Moved ${quantity} ${NAMES[spoken] ?? spoken} of ${material.toLowerCase()} from ${site} to ${to}.`, { reference: ref, validation: { ok: true, messages: [] } })
}

function build(id: string, utterance: string, cmd: Command, voice: boolean, approved?: 'approve' | 'reject'): Pipeline {
  const stages: Stage[] = [
    { id: 'audio', name: 'Audio capture', status: voice ? 'success' : 'skipped', provider: 'browser', ms: voice ? 12 : null, input: {}, output: voice ? { bytes: 48211 } : {}, note: voice ? null : 'text input' },
    { id: 'speech', name: 'Speech understanding', status: voice ? 'success' : 'skipped', provider: voice ? 'mock' : null, ms: voice ? 640 : null, input: {}, output: { text: utterance }, note: voice ? null : 'text input' },
    { id: 'extract', name: 'AI extraction', status: 'simulated', provider: 'rules', ms: 4, input: { transcript: utterance }, output: cmd },
    { id: 'validate', name: 'Validation', status: 'success', provider: 'code', ms: 2, input: cmd, output: {} },
    { id: 'workflow', name: 'Workflow engine', status: 'success', provider: 'code', ms: 3, input: {}, output: {} },
    { id: 'connector', name: 'ERP connector', status: 'waiting', provider: 'simulator', ms: null, input: {}, output: {} },
  ]
  const done = (status: Pipeline['result']['status'], message: string, extra: Partial<Pipeline['result']> = {}): Pipeline => ({
    action_id: id, stages, result: { status, simulated: true, message, command: cmd, needs_approval: status === 'pending_approval', ...extra },
  })
  const stop = (status: 'rejected' | 'needs_clarification', message: string) => {
    stages[3] = { ...stages[3], status: status === 'rejected' ? 'failed' : 'warning', output: { message } }
    stages[4].status = 'skipped'
    stages[5].status = 'skipped'
    return done(status, message, { simulated: false, validation: { ok: false, messages: [message] }, command: status === 'needs_clarification' ? { ...cmd, needs_clarification: message } : cmd })
  }
  if (!sites.length) return stop('rejected', 'No sites set up yet. Add a site or load demo data.')
  if (!cmd.site) return stop('needs_clarification', 'Which site? ' + sites.join(' / '))
  if (!sites.includes(cmd.site)) return stop('rejected', `Unknown site '${cmd.site}'. Known sites: ${sites.join(', ')}.`)
  if (cmd.intent === 'ATTENDANCE_IN' || cmd.intent === 'ATTENDANCE_OUT') return attend(cmd, stages, done, stop)
  if (cmd.intent === 'STATUS_UPDATE' || cmd.intent === 'STATUS_QUERY') return status(cmd, stages, done, stop)
  if (cmd.intent === 'MATERIAL_TRANSFER') return transfer(cmd, stages, done, stop)
  const mat = mats.find((x) => x.site === cmd.site && x.name === cmd.material)
  if (!mat) return stop('rejected', `'${cmd.material ?? 'Material'}' is not set up at ${cmd.site}. Add it in setup.`)
  let qty = cmd.quantity ?? 0
  let conversion: Pipeline['result']['conversion'] = null
  const spoken = cmd.unit ?? mat.unit
  if (spoken !== mat.unit) {
    if (!(spoken in KG && mat.unit in KG)) return stop('rejected', `Unit mismatch: ${mat.name.toLowerCase()} is tracked in ${mat.unit}, you said ${spoken}`)
    qty = (qty * KG[spoken]) / KG[mat.unit]
    conversion = { from_quantity: cmd.quantity ?? 0, from_unit: spoken, to_quantity: qty, to_unit: mat.unit }
  }
  const fin = { ...cmd, unit: mat.unit, quantity: qty }
  stages[2].output = fin
  if (cmd.intent !== 'STOCK_QUERY' && !(qty > 0)) return stop('rejected', 'Quantity must be a positive number.')
  const short = Math.max(0, qty - mat.stock)
  const val = { ok: true, messages: [], available: mat.stock, requested: qty, short }
  const base = { command: fin, validation: val, conversion }
  const label = `${qty} ${mat.unit} of ${mat.name.toLowerCase()}`
  stages[3].output = val
  if (cmd.intent === 'STOCK_QUERY') {
    stages[4].status = 'skipped'
    stages[5].status = 'skipped'
    return done('answered', `${mat.name} in stock at ${mat.site}: ${mat.stock} ${mat.unit}.`, { ...base, validation: { ok: true, messages: [] } })
  }
  const issueShort = cmd.intent === 'MATERIAL_ISSUE' && short > 0
  const needs = cmd.intent === 'PURCHASE_REQUEST' || issueShort
  if (needs && !approved) {
    stages[4].status = 'warning'
    return done('pending_approval', issueShort ? `Shortage at ${mat.site}: ${mat.name} available ${mat.stock}, requested ${qty}, short ${short} ${NAMES[mat.unit] ?? mat.unit}. Approve to raise a purchase request to the manager for ${short} ${NAMES[mat.unit] ?? mat.unit}.` : `Purchase request for ${label} at ${mat.site} awaiting approval.`, base)
  }
  if (approved === 'reject') {
    stages[4].status = 'warning'
    stages[5].status = 'skipped'
    return done('rejected', 'Action rejected.', base)
  }
  const reference = needs ? 'PR-' + (1026 + n) : cmd.intent === 'MATERIAL_ISSUE' ? 'ISS-' + (1025 + n) : 'GRN-' + (1024 + n)
  if (!needs) mat.stock += cmd.intent === 'MATERIAL_ISSUE' ? -qty : qty
  mat.used = true
  stages[5] = { ...stages[5], status: 'simulated', ms: 9, output: { reference } }
  const verb = needs ? 'requested' : cmd.intent === 'MATERIAL_ISSUE' ? 'issued' : 'received'
  if (needs) {
    const pq = issueShort ? short : qty
    const req: PurchaseRequest = { id: rid++, ref: reference, site: mat.site, material: mat.name, quantity: pq, unit: mat.unit, status: 'raised', created_at: new Date().toISOString() }
    prs.unshift(req)
    return done('completed', `Purchase request ${reference} raised to the manager: ${pq} ${NAMES[mat.unit] ?? mat.unit} of ${mat.name} for ${mat.site}.`, { ...base, reference, request: req })
  }
  return done('completed', `${label} ${verb} for ${mat.site}.`, { ...base, reference })
}

async function run(utterance: string, voice: boolean) {
  await wait(500)
  const id = 'a_' + ++n
  const p = withReply(build(id, utterance, parse(utterance), voice), utterance)
  actions.set(id, p)
  return p
}
// Mock only: with no location sent, "(inside)" / "(outside)" in a typed phrase fakes a position near the demo site.
function pickLoc(t: string, l?: Loc | null): Loc | null {
  if (l) return l
  const s = siteLoc['Tower A']
  if (!s?.lat || !s?.lng) return null
  if (/\(inside\)/i.test(t)) return { lat: s.lat + 0.0006, lng: s.lng + 0.0004, accuracy: 12 }
  if (/\(outside\)/i.test(t)) return { lat: s.lat - 0.004, lng: s.lng + 0.003, accuracy: 20 }
  return null
}
export const voice = (_b: Blob, l?: Loc | null) => { curLoc = l ?? null; return run('টাওয়ার সি তে ১০ বস্তা সিমেন্ট এসেছে', true) }
export const text = (t: string, l?: Loc | null) => { curLoc = pickLoc(t, l); return run(t.replace(/\s*\((?:inside|outside)\)/i, ''), false) }
const transcript = (p: Pipeline) => (p.stages[2].input as { transcript: string }).transcript
export async function act(id: string, what: 'approve' | 'reject') {
  await wait(300)
  const p = actions.get(id)!
  const next = withReply(build(id, transcript(p), p.result.command!, p.stages[0].status === 'success', what), transcript(p))
  actions.set(id, next)
  return next
}

// Mock insights: fixed illustrative rows, only once demo data exists (labelled as demo history).
export const insights = async (): Promise<Insights> => {
  const demo = mats.filter((x) => x.site === 'Tower A')
  const cement = demo.find((x) => x.name === 'Cement')
  const steel = demo.find((x) => x.name === 'Steel')
  return {
    method: '7-day moving average and a robust outlier check; estimates only',
    uses_demo_history: demo.length > 0,
    forecast: [
      ...(cement ? [{ site: 'Tower A', material: 'Cement', unit: cement.unit, stock: cement.stock, daily_rate: 6.6, days_left: Math.round((cement.stock / 6.6) * 10) / 10, suggested_reorder: Math.max(0, Math.ceil(7 * 6.6 - cement.stock)), level: cement.stock / 6.6 <= 2 ? 'critical' as const : cement.stock / 6.6 <= 5 ? 'soon' as const : 'ok' as const }] : []),
      ...(steel ? [{ site: 'Tower A', material: 'Steel', unit: steel.unit, stock: steel.stock, daily_rate: 0.3, days_left: Math.round((steel.stock / 0.3) * 10) / 10, suggested_reorder: Math.max(0, Math.ceil(7 * 0.3 - steel.stock)), level: 'ok' as const }] : []),
    ],
    unusual: cement ? [{ site: 'Tower A', material: 'Cement', unit: cement.unit, quantity: 30, typical: 7, ratio: 4.3, ts: new Date().toISOString(), action_id: 'a_demo' }] : [],
  }
}
