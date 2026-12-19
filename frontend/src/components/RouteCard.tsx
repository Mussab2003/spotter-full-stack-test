import { memo } from 'react'
import { formatArrival, formatDuration, formatMiles } from '../lib/format'
import { RISK_LEVELS, RISK_STYLE } from '../lib/risk'
import type { Risk, Route } from '../types'

interface Props {
  route: Route
  departure: string
  recommended: boolean
  selected: boolean
  onSelect: (id: string) => void
}

const BAR_ORDER: Risk[] = [...RISK_LEVELS, 'unknown']

export const RouteCard = memo(function RouteCard({
  route,
  departure,
  recommended,
  selected,
  onSelect,
}: Props) {
  const miles = route.miles_by_risk
  return (
    <button type="button" className="route-card" aria-pressed={selected} onClick={() => onSelect(route.id)}>
      <span className="route-title">
        <span className="route-letter">{route.id}</span>
        <span className="route-names">
          <span className="route-name">{route.name}</span>
          <span className="muted small">{route.roads.join(' · ')}</span>
        </span>
        {recommended && miles.no_travel === 0 && <span className="pill pill--blue">Recommended</span>}
        {miles.no_travel > 0 && <span className="pill pill--dark">No-travel zone</span>}
      </span>
      <span className="route-time">
        <span className="route-duration">{formatDuration(route.minutes)}</span>
        <span>
          {formatMiles(route.miles)} mi · arrive {formatArrival(route.arrival, departure)}
        </span>
      </span>
      <span className="risk-bar" aria-hidden="true">
        {BAR_ORDER.filter((risk) => miles[risk] > 0).map((risk) => (
          <span key={risk} style={{ flexGrow: miles[risk], background: RISK_STYLE[risk].color }} />
        ))}
      </span>
      <span className="route-facts">
        {miles.no_travel > 0 && <Fact label="No travel" value={`${formatMiles(miles.no_travel)} mi`} />}
        <Fact label="Severe" value={`${formatMiles(miles.severe)} mi`} />
        <Fact label="High" value={`${formatMiles(miles.high)} mi`} />
        <Fact
          label="Avg risk"
          value={route.average_risk === null ? 'Unknown' : `${route.average_risk.toFixed(1)} / 4`}
        />
        {miles.unknown > 0 && <Fact label="No forecast" value={`${formatMiles(miles.unknown)} mi`} />}
      </span>
    </button>
  )
})

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <span className="fact">
      <span className="muted tiny">{label}</span> <span className="fact-value">{value}</span>
    </span>
  )
}
