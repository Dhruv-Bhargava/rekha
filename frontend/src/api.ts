export type Role = 'customer' | 'analyst' | 'guardian'
export type Band = 'NORMAL' | 'WARNING' | 'HIGH' | 'CRITICAL'
export interface EventRow {
  event_id: string
  event_type: string
  occurred_at: string
  provenance: string
  amount_minor: number | null
}
export interface Profile {
  count: number
  model_ready: boolean
  median_minor?: number
  mad_minor?: number
  p95_minor?: number
  daily_frequency?: number
  recipient_count?: number
  recent_velocity?: number
  hours?: number[]
  provenance?: string
  confidence?: string
  familiarity?: number | null
  anomaly_score?: number
  unusual_amount?: boolean
  unusual_frequency?: boolean
  preview?: EventRow[]
  total_rows?: number
}
export interface Case {
  case_id: string
  band: Band
  score?: number
  scoring_ms?: number
  state: string
  guardian_status: string
  amount_minor: number | null
  provenance: string
  recommendation: string | null
  recommended_action?: string
  decision?: string | null
  reasons?: string[]
  reason?: string
  layer1?: number
  layer2?: number
  context_boost?: number
  timeline?: EventRow[]
  progression?: {score: number; evaluated_at: string}[]
  behaviour?: Profile
  missing_signals?: string[]
  factors?: {type: string; points: number; evidence_id: string}[]
}
export interface Snapshot {
  role: Role
  sequence: number
  paired: boolean
  scenarios: Record<string, {index: number; total: number; clock: string}>
  cases: Case[]
}
export const money = (amount?: number | null) => amount == null ? 'Unspecified' :
  new Intl.NumberFormat('en-IN', {style: 'currency', currency: 'INR', maximumFractionDigits: amount % 100 ? 2 : 0}).format(amount / 100)
export const words = (value: string) => value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase())
export async function api<T>(path: string, token = '', body?: unknown): Promise<T> {
  const response = await fetch('/api/v1' + path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: {
      ...(token ? {Authorization: 'Bearer ' + token} : {}),
      ...(body === undefined ? {} : {'Content-Type': 'application/json', 'Idempotency-Key': crypto.randomUUID?.() ?? String(Math.random())}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    const failure = await response.json().catch(() => ({}))
    throw new Error(failure.message ?? 'Service unavailable (' + response.status + ')')
  }
  return response.json()
}

