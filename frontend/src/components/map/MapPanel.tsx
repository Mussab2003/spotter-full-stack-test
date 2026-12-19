import { useState } from 'react'
import type { Loadable } from '../../hooks/useTripPlan'
import { formatDuration, formatMiles } from '../../lib/format'
import { RISK_LEVELS, RISK_STYLE } from '../../lib/risk'
import type { Heatmap, Risk, Route, TripPlan } from '../../types'
import { ForecastSlider } from './ForecastSlider'
import { RouteMap } from './RouteMap'

interface Props {
  plan: TripPlan | null
  selected: Route | null
  onSelect: (id: string) => void
  heatmap: Loadable<Heatmap>
  onRetryHeatmap: () => void
}

export default function MapPanel({ plan, selected, onSelect, heatmap, onRetryHeatmap }: Props) {
  // The hour lives here, so dragging the slider only re-renders the map controls.
  const [hour, setHour] = useState(0)
  const [heatOn, setHeatOn] = useState(true)

  const hasUnknown = plan?.routes.some((route) => route.miles_by_risk.unknown > 0) ?? false
  const legend: Risk[] = hasUnknown ? [...RISK_LEVELS, 'unknown'] : [...RISK_LEVELS]

  return (
    <section className="map-panel" aria-label="Route map">
      {plan && selected && (
        <p className="visually-hidden">
          Map: Route {selected.id} {selected.name} is selected, {formatMiles(selected.miles)} miles,{' '}
          {formatDuration(selected.minutes)}. {selected.checkpoints.length} weather checkpoints, worst level{' '}
          {RISK_STYLE[selected.worst_risk].label}. Details are in the checkpoint table below.
        </p>
      )}

      <div className="map-top">
        <ul className="legend" aria-label="Risk legend">
          {legend.map((risk) => (
            <li key={risk}>
              <span
                className="legend-dot"
                style={{ background: RISK_STYLE[risk].color }}
                aria-hidden="true"
              />
              {RISK_STYLE[risk].label}
            </li>
          ))}
        </ul>
        <button
          type="button"
          className="heat-toggle"
          aria-pressed={heatOn}
          onClick={() => setHeatOn(!heatOn)}
        >
          Weather heatmap<span aria-hidden="true">: {heatOn ? 'On' : 'Off'}</span>
        </button>
      </div>

      <div className="map-stage">
        <RouteMap
          plan={plan}
          selectedId={selected?.id ?? null}
          onSelect={onSelect}
          heatmap={heatOn && heatmap.status === 'ready' ? heatmap.data : null}
          hour={hour}
        />
      </div>

      {heatOn && heatmap.status !== 'idle' && (
        <div className="map-bottom">
          {heatmap.status === 'loading' && (
            <p className="forecast" role="status">
              Loading the 48-hour forecast…
            </p>
          )}
          {heatmap.status === 'error' && (
            <div className="forecast forecast-head" role="alert">
              The weather heatmap could not be loaded.
              <button type="button" className="secondary" onClick={onRetryHeatmap}>
                Try again
              </button>
            </div>
          )}
          {heatmap.status === 'ready' && (
            <ForecastSlider start={heatmap.data.start} hour={hour} onChange={setHour} />
          )}
        </div>
      )}
    </section>
  )
}
