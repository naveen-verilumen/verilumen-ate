import type { CatalogLot, EvaluationCurve, ModelJustification, SessionView } from '../types/session'

export class ApiError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...(init?.headers ?? {}),
      },
    })
  } catch {
    throw new ApiError('Backend unavailable. Start the Python API and try again.')
  }
  if (!response.ok) {
    let message = `Request failed (${response.status}).`
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string' && body.detail.trim()) {
        message = body.detail
      }
    } catch {
      // The status text above is enough when the body is empty.
    }
    throw new ApiError(message)
  }
  return (await response.json()) as T
}

export function fetchCatalog(): Promise<{ lots: CatalogLot[] }> {
  return request('/api/catalog')
}

export function fetchEvaluation(): Promise<EvaluationCurve> {
  return request('/api/evaluation/cumulative')
}

const DASHBOARD_POLICY = 'ml_adaptive'

export function startSession(lotId: string, dieId: string): Promise<SessionView> {
  return request('/api/session/start', {
    method: 'POST',
    body: JSON.stringify({ lot_id: lotId, die_id: dieId, policy: DASHBOARD_POLICY }),
  })
}

export function startNewDie(lotId: string): Promise<SessionView> {
  return request('/api/session/start-new-die', {
    method: 'POST',
    body: JSON.stringify({ lot_id: lotId, policy: DASHBOARD_POLICY }),
  })
}

export function observe(sessionId: string, patternId: number, result: 'PASS' | 'FAIL'): Promise<SessionView> {
  return request('/api/session/observe', {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId, pattern_id: patternId, result }),
  })
}

export function simulateSelected(sessionId: string): Promise<SessionView> {
  return request('/api/session/simulate', {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId }),
  })
}

export function fetchState(sessionId: string): Promise<SessionView> {
  return request(`/api/session/state?session_id=${encodeURIComponent(sessionId)}`)
}

export function resetSession(sessionId: string): Promise<SessionView> {
  return request('/api/session/reset', {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId }),
  })
}

export interface RlPattern {
  rank: number
  pattern_id: number
  label: string
  score: number | null
  q_value?: number | null
}

export interface RlPolicyOutput {
  implementation: string
  status: 'ready' | 'unavailable'
  message: string
  score_available?: boolean
  score_label?: string | null
  model_version?: string | null
  artifact_status?: string | null
  patterns: RlPattern[]
  comparison?: { both: number[]; rf_only: number[]; rl_only: number[] } | null
}

export interface RlOutput {
  session_id: string
  lot_id: string
  die_id: string
  pattern_count: number
  number_executed: number
  number_remaining: number
  latest_outcome: { pattern_id: number; label: string; result: 'PASS' | 'FAIL' } | null
  dqn: RlPolicyOutput
}

export function fetchRlOutput(sessionId: string): Promise<RlOutput> {
  return request<RlOutput>(`/api/session/rl-output?session_id=${encodeURIComponent(sessionId)}`).then((body) => {
    if (!body || body.dqn?.status == null) {
      throw new ApiError('Reinforcement learning output is unavailable.')
    }
    return body
  })
}

export function fetchModelJustification(
  sessionId: string | null,
  patternId: number,
  lotId?: string,
): Promise<ModelJustification> {
  const params = new URLSearchParams({ pattern_id: String(patternId) })
  if (sessionId) params.append('session_id', sessionId)
  if (lotId) params.append('lot_id', lotId)
  return request(`/api/session/model-justification?${params.toString()}`)
}
