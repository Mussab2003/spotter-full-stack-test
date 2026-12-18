import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, fetchHeatmap, planTrip } from '../api/client'
import type { Heatmap, TripPlan, TripRequest } from '../types'

export interface TripState {
  status: 'idle' | 'loading' | 'ready' | 'error'
  /** The last request sent, kept so a failed one can be retried. */
  request: TripRequest | null
  plan: TripPlan | null
  error: ApiError | null
  heatmap: Heatmap | null
  heatmapStatus: 'idle' | 'loading' | 'ready' | 'error'
}

const IDLE: TripState = {
  status: 'idle',
  request: null,
  plan: null,
  error: null,
  heatmap: null,
  heatmapStatus: 'idle',
}

/** Loads the routes first, then the heatmap, so the answer is never held up by the map layer. */
export function useTripPlan() {
  const [state, setState] = useState<TripState>(IDLE)
  const controller = useRef<AbortController | null>(null)

  useEffect(() => () => controller.current?.abort(), [])

  const loadHeatmap = useCallback(async (request: TripRequest, signal: AbortSignal) => {
    setState((s) => ({ ...s, heatmap: null, heatmapStatus: 'loading' }))
    try {
      const heatmap = await fetchHeatmap(request, signal)
      if (!signal.aborted) setState((s) => ({ ...s, heatmap, heatmapStatus: 'ready' }))
    } catch {
      if (!signal.aborted) setState((s) => ({ ...s, heatmapStatus: 'error' }))
    }
  }, [])

  const submit = useCallback(
    async (request: TripRequest) => {
      controller.current?.abort() // a newer search always wins
      const current = new AbortController()
      controller.current = current
      setState({ ...IDLE, status: 'loading', request })
      try {
        const plan = await planTrip(request, current.signal)
        if (current.signal.aborted) return
        setState((s) => ({ ...s, status: 'ready', plan }))
        if (plan.routes.length > 0) await loadHeatmap(request, current.signal)
      } catch (cause) {
        if (current.signal.aborted) return
        const error =
          cause instanceof ApiError ? cause : new ApiError('Something went wrong. Please try again.')
        setState((s) => ({ ...s, status: 'error', error }))
      }
    },
    [loadHeatmap],
  )

  const retryHeatmap = useCallback(() => {
    if (state.request && controller.current) void loadHeatmap(state.request, controller.current.signal)
  }, [state.request, loadHeatmap])

  return { ...state, submit, retryHeatmap }
}
