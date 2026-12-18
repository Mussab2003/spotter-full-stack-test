import { useState } from 'react'
import { USING_SAMPLE_DATA } from './api/client'
import { CheckpointTable } from './components/CheckpointTable'
import { Header } from './components/Header'
import { RouteResults } from './components/RouteResults'
import { TripForm } from './components/TripForm'
import { useTripPlan } from './hooks/useTripPlan'
import type { TripRequest } from './types'

export default function App() {
  const trip = useTripPlan()
  const [pickedId, setPickedId] = useState<string | null>(null)

  const { plan } = trip
  const selected = plan?.routes.find((route) => route.id === pickedId) ?? plan?.routes[0] ?? null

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
            error={trip.error}
            selectedId={selected?.id ?? null}
            onSelect={setPickedId}
            onRetry={() => trip.request && submit(trip.request)}
          />
        </div>
        <div className="content">
          {plan && selected && <CheckpointTable route={selected} spacing={plan.checkpoint_miles} />}
        </div>
      </main>
    </>
  )
}
