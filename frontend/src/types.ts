export type Status = 'waiting' | 'processing' | 'success' | 'warning' | 'failed' | 'simulated' | 'skipped'

export interface Stage {
  id: string
  name: string
  status: Status
  provider?: string | null
  ms?: number | null
  input?: unknown
  output?: unknown
  note?: string | null
}

export interface Validation {
  ok: boolean
  messages: string[]
  available?: number | null
  requested?: number | null
  short?: number | null
}

export interface Command {
  intent?: string
  site?: string | null
  material?: string | null
  quantity?: number | null
  unit?: string | null
  confidence?: number | null
  evidence?: string | null
  needs_clarification?: string | null
  person?: string | null
  headcount?: number | null
  task?: string | null
  percent?: number | null
  to_site?: string | null
}

export interface Result {
  status: 'completed' | 'warning' | 'pending_approval' | 'answered' | 'rejected' | 'failed' | 'needs_clarification'
  simulated?: boolean
  message?: string
  reply?: string
  reply_provider?: string
  reply_ms?: number
  reference?: string | null
  command?: Command
  validation?: Validation
  needs_approval?: boolean
  attendance?: AttendanceResult | null
  request?: PurchaseRequest | null
  insight?: { kind: 'unusual'; typical: number; ratio: number } | null
  // optional: shown when the backend sends it
  conversion?: { from_quantity: number; from_unit: string; to_quantity: number; to_unit: string } | null
}

export interface Pipeline {
  action_id: string
  stages: Stage[]
  result: Result
}

export interface Mode {
  provider?: string
  mode: string
  model?: string
}

export interface ProviderOption {
  id: string
  label: string
  available: boolean
  reason: string | null
}

export interface ProviderGroup {
  selected: string
  options: ProviderOption[]
}

export interface Providers {
  stt: ProviderGroup
  llm: ProviderGroup
}

export interface Health {
  stt: Mode
  llm: Mode
  connector: Mode
  db?: string
}

export interface Unit {
  code: string
  dimension: string
}

export interface SetupMaterial {
  id: number | string
  name: string
  unit: string
  opening_stock: number
  stock: number
}

export interface SetupSite {
  name: string
  lat?: number | null
  lng?: number | null
  radius_m?: number | null
  materials: SetupMaterial[]
}

export interface Setup {
  units: Unit[]
  sites: SetupSite[]
  checkpoints: string[]
}

export interface Loc {
  lat: number
  lng: number
  accuracy?: number | null
}

export type LocationStatus = 'inside site' | 'outside site' | 'not captured' | 'site has no location'

export interface AttendanceResult {
  kind: 'in' | 'out'
  site: string
  person: string
  ts: string
  distance_m?: number | null
  radius_m?: number | null
  within_radius?: boolean | null
  location_status: LocationStatus
  lat?: number | null
  lng?: number | null
  site_lat?: number | null
  site_lng?: number | null
  duration_min?: number | null
}

export interface AttendanceRecord extends AttendanceResult {
  id: number | string
  headcount?: number
}

export interface AttendanceList {
  on_site: { site: string; person: string; headcount: number; since: string }[]
  recent: AttendanceRecord[]
}

export interface StatusItem {
  id: number | string
  site: string
  task: string
  percent: number
  note?: string | null
  updated_at: string
  known: boolean
}

export interface ActionRow {
  id: string
  utterance?: string | null
  intent?: string | null
  status: string
  message?: string | null
  created_at: string
}

export interface PurchaseRequest {
  id: number | string
  ref: string
  site: string
  material: string
  quantity: number
  unit: string
  status: string
  created_at: string
}

export interface ForecastRow {
  site: string
  material: string
  unit: string
  stock: number
  daily_rate: number
  days_left: number | null
  suggested_reorder: number
  level: 'critical' | 'soon' | 'ok'
}

export interface UnusualRow {
  site: string
  material: string
  unit: string
  quantity: number
  typical: number
  ratio: number
  ts: string
  action_id: string
}

export interface Insights {
  method: string
  uses_demo_history: boolean
  forecast: ForecastRow[]
  unusual: UnusualRow[]
}
