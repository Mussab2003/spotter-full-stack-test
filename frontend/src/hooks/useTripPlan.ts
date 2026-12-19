import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, fetchHeatmap, planTrip } from '../api/client'
import type { Heatmap, TripPlan, TripRequest } from '../types'

/** One request's progress. Data exists only when ready, and an error only when it failed. */
export type Loadable<T> =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'ready'; data: T }
  | { status: 'error'; error: ApiError }

const IDLE = { status: 'idle' } as const
const LOADING = { status: 'loading' } as const

const failure = (cause: unknown) => ({
  status: 'error' as const,
  error: cause instanceof ApiError ? cause : new ApiError('Something went wrong. Please try again.'),
})

/** Loads the routes first, then the heatmap, so the answer is never held up by the map layer. */
export function useTripPlan() {
  const [request, setRequest] = useState<TripRequest | null>(null)
  const [plan, setPlan] = useState<Loadable<TripPlan>>(IDLE)
  const [heatmap, setHeatmap] = useState<Loadable<Heatmap>>(IDLE)
  const controller = useRef<AbortController | null>(null)

  useEffect(() => () => controller.current?.abort(), [])

  const loadHeatmap = useCallback(async (data: TripPlan, signal: AbortSignal) => {
    setHeatmap(LOADING)
    try {
      const loaded = await fetchHeatmap(data, signal)
      if (!signal.aborted) setHeatmap({ status: 'ready', data: loaded })
    } catch (cause) {
      if (!signal.aborted) setHeatmap(failure(cause))
    }
  }, [])

  const submit = useCallback(
    async (trip: TripRequest) => {
      controller.current?.abort() // a newer search always wins
      const { signal } = (controller.current = new AbortController())
      setRequest(trip)
      setPlan(LOADING)
      setHeatmap(IDLE)
      try {
        const data = await planTrip(trip, signal)
        if (signal.aborted) return
        setPlan({ status: 'ready', data })
        if (data.routes.length > 0) await loadHeatmap(data, signal)
      } catch (cause) {
        if (!signal.aborted) setPlan(failure(cause))
      }
    },
    [loadHeatmap],
  )

  const retryHeatmap = useCallback(() => {
    if (plan.status === 'ready' && controller.current) void loadHeatmap(plan.data, controller.current.signal)
  }, [plan, loadHeatmap])

  return { request, plan, heatmap, submit, retryHeatmap }
}
