import { lazy, Suspense, useState } from 'react'
import { USING_SAMPLE_DATA } from './api/client'
import { CheckpointTable } from './components/CheckpointTable'
import { Footer } from './components/Footer'
import { Header } from './components/Header'
import { RouteResults } from './components/RouteResults'
import { TripForm } from './components/TripForm'
import { useTripPlan } from './hooks/useTripPlan'
import type { TripRequest } from './types'

// The map library is large, so the form appears without waiting for it.
const MapPanel = lazy(() => import('./components/MapPanel'))

export default function App() {
  const trip = useTripPlan()
  const [pickedId, setPickedId] = useState<string | null>(null)

  const { plan } = trip
  const selected = plan?.routes.find((route) => route.id === pickedId) ?? plan?.routes[0] ?? null

  // The heatmap covers more places and hours than the plan, so it can have warnings of its own.
  const warnings = [...new Set([...(plan?.warnings ?? []), ...(trip.heatmap?.warnings ?? [])])]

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
            loading={trip.status === 'loading'}
            error={trip.error}
            onSubmit={submit}
          />
          <RouteResults
            status={trip.status}
            plan={plan}
            warnings={warnings}
            error={trip.error}
            selectedId={selected?.id ?? null}
            onSelect={setPickedId}
            onRetry={() => trip.request && submit(trip.request)}
          />
        </div>
        <div className="content">
          <Suspense fallback={<div className="map-panel map-panel--empty">Loading map…</div>}>
            <MapPanel
              plan={plan}
              selected={selected}
              onSelect={setPickedId}
              heatmap={trip.heatmap}
              heatmapStatus={trip.heatmapStatus}
              onRetryHeatmap={trip.retryHeatmap}
            />
          </Suspense>
          {plan && selected && <CheckpointTable route={selected} spacing={plan.checkpoint_miles} />}
        </div>
      </main>
      <Footer />
    </>
  )
}
