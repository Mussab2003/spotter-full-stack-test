import { useEffect, useRef } from 'react'
import type { Loadable } from '../hooks/useTripPlan'
import { isWideLayout, prefersReducedMotion } from '../lib/media'
import type { TripPlan } from '../types'
import { RouteCard } from './RouteCard'

interface Props {
  plan: Loadable<TripPlan>
  warnings: string[]
  selectedId: string | null
  onSelect: (id: string) => void
  onRetry: () => void
}

export function RouteResults({ plan, warnings, selectedId, onSelect, onRetry }: Props) {
  const section = useRef<HTMLElement>(null)
  const loading = plan.status === 'loading'

  // On a phone the results start below the screen, so a search would seem to do nothing.
  // Beside the map there is no need to scroll, and it would hide the map.
  useEffect(() => {
    if (!loading || !section.current || isWideLayout()) return
    if (section.current.getBoundingClientRect().top > window.innerHeight * 0.7) {
      section.current.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth' })
    }
  }, [loading])

  return (
    <section
      ref={section}
      id="results"
      className="results"
      aria-label="Route options"
      aria-busy={loading}
      tabIndex={-1}
    >
      <div aria-live="polite" className="results">
        {plan.status === 'idle' && (
          <p className="card muted">
            Enter a trip to compare up to three routes by weather risk and travel time.
          </p>
        )}
        {loading && <LoadingCards />}
        {/* A field error is shown beside its input instead. */}
        {plan.status === 'error' && !plan.error.field && (
          <div className="banner banner--error" role="alert">
            <p>{plan.error.message}</p>
            {plan.error.retryable && (
              <button type="button" className="secondary" onClick={onRetry}>
                Try again
              </button>
            )}
          </div>
        )}
        {plan.status === 'ready' && <Summary plan={plan.data} warnings={warnings} />}
      </div>
      {plan.status === 'ready' && plan.data.routes.length > 0 && (
        <ul className="route-list">
          {plan.data.routes.map((route) => (
            <li key={route.id}>
              <RouteCard
                route={route}
                departure={plan.data.departure}
                recommended={route.id === plan.data.recommended_route_id}
                selected={route.id === selectedId}
                onSelect={onSelect}
              />
            </li>
          ))}
        </ul>
      )}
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
        {best && !blocked && <p className="reason small">{plan.reason}</p>}
      </div>
      {warnings.map((warning) => (
        <p key={warning} className="banner">
          {warning}
        </p>
      ))}
      {/* The cards mark a normal pick themselves, so only a missing or unsafe one needs a banner. */}
      {!best && <p className="banner">{plan.reason}</p>}
      {blocked && (
        <p className="banner banner--error">
          {plan.reason} Route {best.id} is the least risky option.
        </p>
      )}
    </>
  )
}

function LoadingCards() {
  return (
    <>
      <p className="muted small">
        Finding routes and checking the weather along each one… Long trips can take up to half a minute.
      </p>
      <div className="route-list" aria-hidden="true">
        <div className="skeleton" />
        <div className="skeleton" />
        <div className="skeleton" />
      </div>
    </>
  )
}
