import type { Heatmap, TripPlan, TripRequest } from '../types'
import { toHeatmap, toTripPlan, type ServerHeatmap, type ServerPlan } from './mapping'

interface ErrorDetails {
  field?: string | null
  retryable?: boolean
}

export class ApiError extends Error {
  /** The form field at fault, if there is one. */
  readonly field: string | null
  /** False when the same request would only fail again. */
  readonly retryable: boolean

  constructor(message: string, { field = null, retryable = true }: ErrorDetails = {}) {
    super(message)
    this.name = 'ApiError'
    this.field = field
    this.retryable = retryable
  }
}

/** A long first trip can take over 30 s while backup services answer. The server gives up at 120 s. */
const TIMEOUT_MS = 125_000

const BASE = import.meta.env.VITE_API_BASE_URL ?? ''
/** Set by `npm run dev:sample` only; real builds never contain the sample data. */
export const USING_SAMPLE_DATA = import.meta.env.MODE === 'sample'

async function post<T>(path: string, body: unknown, signal: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(BASE + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: AbortSignal.any([signal, AbortSignal.timeout(TIMEOUT_MS)]),
    })
  } catch (error) {
    if (signal.aborted) throw error
    if (error instanceof DOMException && error.name === 'TimeoutError') {
      throw new ApiError('The server took too long to answer. Please try again.')
    }
    throw new ApiError('Could not reach the server. Check your connection and try again.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok || data === null) {
    const detail = data?.error
    throw new ApiError(detail?.message ?? 'The server had a problem planning this trip. Please try again.', {
      field: detail?.field ?? null,
      retryable: response.status !== 400 && response.status !== 422, // the trip itself is the problem
    })
  }
  return data as T
}

export async function planTrip(request: TripRequest, signal: AbortSignal): Promise<TripPlan> {
  if (USING_SAMPLE_DATA) return (await import('./sample')).samplePlan(request)
  return toTripPlan(await post<ServerPlan>('/api/v1/trips/plan', request, signal))
}

/** Place names matching what has been typed. They only help with typing, so a failure just means none. */
export async function fetchPlaces(text: string, signal: AbortSignal): Promise<string[]> {
  if (USING_SAMPLE_DATA) return []
  const query = new URLSearchParams({ q: text })
  const response = await fetch(`${BASE}/api/v1/trips/places?${query}`, { signal })
  return response.ok ? ((await response.json()) as { places: string[] }).places : []
}

/** Sends back the points from the plan, so the server never has to look up or store the routes. */
export async function fetchHeatmap(plan: TripPlan, signal: AbortSignal): Promise<Heatmap> {
  if (USING_SAMPLE_DATA) return (await import('./sample')).sampleHeatmap(plan)
  const body = { points: plan.heatmap_points, departure: plan.departure, load_lb: plan.load_lb }
  return toHeatmap(await post<ServerHeatmap>('/api/v1/trips/heatmap', body, signal))
}
