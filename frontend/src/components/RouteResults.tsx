import type { ApiError } from '../api/client'
import type { TripState } from '../hooks/useTripPlan'
import type { TripPlan } from '../types'
import { RouteCard } from './RouteCard'

interface Props {
  status: TripState['status']
  plan: TripPlan | null
  warnings: string[]
  error: ApiError | null
  selectedId: string | null
  onSelect: (id: string) => void
  onRetry: () => void
}

export function RouteResults({ status, plan, warnings, error, selectedId, onSelect, onRetry }: Props) {
  return (
    <section id="results" className="results" aria-label="Route options" aria-busy={status === 'loading'} tabIndex={-1}>
      <div aria-live="polite" className="results">
        {status === 'idle' && (
          <p className="card muted">Enter a trip to compare three routes by weather risk and travel time.</p>
        )}
        {status === 'loading' && <LoadingCards />}
        {/* A field error is shown beside its input, and retrying the same request won't fix it. */}
        {status === 'error' && !error?.field && (
          <div className="banner banner--error" role="alert">
            <p>{error?.message}</p>
            <button type="button" className="secondary" onClick={onRetry}>
              Try again
            </button>
          </div>
        )}
        {plan && <Summary plan={plan} warnings={warnings} />}
      </div>
      {plan?.routes.map((route) => (
        <RouteCard
          key={route.id}
          route={route}
          departure={plan.departure}
          recommended={route.id === plan.recommended_route_id}
          selected={route.id === selectedId}
          onSelect={onSelect}
        />
      ))}
    </section>
  )
}

function Summary({ plan, warnings }: { plan: TripPlan; warnings: string[] }) {
  const count = plan.routes.length
  if (count === 0) {
    return <p className="card">No drivable route was found between these places. Try a nearby city.</p>
  }
  const best = plan.routes.find((route) => route.id === plan.recommended_route_id)
  const blocked = best !== undefined && best.miles_by_risk.no_travel > 0
  return (
    <>
      <div>
        <h2>{count === 1 ? '1 route option' : `${count} route options`}</h2>
        <p className="muted small">
          {plan.origin.label} to {plan.destination.label}
        </p>
        <p className="muted small">
          Ranked by no-travel, severe, then high-risk miles; then average risk; then time.
        </p>
      </div>
      {warnings.map((warning) => (
        <p key={warning} className="banner">
          {warning}
        </p>
      ))}
      <div className="recommendation">
        <span className="pill pill--light">
          {!best ? 'No recommendation' : blocked ? 'Do not travel · least risky option' : 'Recommended'}
        </span>
        {best && (
          <div className="recommendation-name">
            Route {best.id} · {best.name}
          </div>
        )}
        <p>{plan.reason}</p>
      </div>
    </>
  )
}

function LoadingCards() {
  return (
    <>
      <p className="muted small">Finding routes and checking the weather along each one… Long trips can take up to half a minute.</p>
      <div className="skeleton" aria-hidden="true" />
      <div className="skeleton" aria-hidden="true" />
      <div className="skeleton" aria-hidden="true" />
    </>
  )
}
