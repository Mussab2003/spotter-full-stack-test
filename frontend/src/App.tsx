import { lazy, Suspense, useState } from 'react'
import { USING_SAMPLE_DATA } from './api/client'
import { CheckpointTable } from './components/CheckpointTable'
import { ErrorBoundary } from './components/ErrorBoundary'
import { Footer } from './components/Footer'
import { Header } from './components/Header'
import { RouteResults } from './components/RouteResults'
import { TripForm } from './components/TripForm'
import { useTripPlan } from './hooks/useTripPlan'
import type { TripRequest } from './types'

// The map library is large, so the form appears without waiting for it.
const MapPanel = lazy(() => import('./components/map/MapPanel'))

export default function App() {
  const trip = useTripPlan()
  const [pickedId, setPickedId] = useState<string | null>(null)

  const plan = trip.plan.status === 'ready' ? trip.plan.data : null
  const heatmap = trip.heatmap.status === 'ready' ? trip.heatmap.data : null
  const selected = plan?.routes.find((route) => route.id === pickedId) ?? plan?.routes[0] ?? null

  // The heatmap covers more places and hours than the plan, so it can have warnings of its own.
  const warnings = [...new Set([...(plan?.warnings ?? []), ...(heatmap?.warnings ?? [])])]

  const submit = (request: TripRequest) => {
    setPickedId(null)
    void trip.submit(request)
  }

  return (
    <>
      <a className="skip-link" href="#results">
        Skip to route options
      </a>
      <Header usingSampleData={USING_SAMPLE_DATA} />
      <main className="layout">
        <div className="sidebar">
          <TripForm
            submitted={trip.request}
            loading={trip.plan.status === 'loading'}
            error={trip.plan.status === 'error' ? trip.plan.error : null}
            onSubmit={submit}
          />
          <RouteResults
            plan={trip.plan}
            warnings={warnings}
            selectedId={selected?.id ?? null}
            onSelect={setPickedId}
            onRetry={() => trip.request && submit(trip.request)}
          />
        </div>
        <div className="content">
          <ErrorBoundary message="The map could not be loaded. The routes and checkpoints still work.">
            <Suspense fallback={<div className="map-panel map-panel--empty">Loading map…</div>}>
              <MapPanel
                plan={plan}
                selected={selected}
                onSelect={setPickedId}
                heatmap={trip.heatmap}
                onRetryHeatmap={trip.retryHeatmap}
              />
            </Suspense>
          </ErrorBoundary>
          {plan && selected && <CheckpointTable route={selected} spacing={plan.checkpoint_miles} />}
        </div>
      </main>
      <Footer />
    </>
  )
}
