import { memo } from 'react'
import { formatDateTime, formatReading } from '../lib/format'
import type { Route, Spacing } from '../types'
import { RiskChip } from './RiskChip'

/** Memoized so moving the forecast slider never re-renders the rows. */
export const CheckpointTable = memo(function CheckpointTable({ route, spacing }: { route: Route; spacing: Spacing }) {
  return (
    <section className="card checkpoints" aria-labelledby="checkpoints-title">
      <div className="checkpoints-head">
        <h2 id="checkpoints-title">
          Checkpoints · Route {route.id} {route.name}
        </h2>
        <span className="muted small">Every {spacing} mi · weather at the truck's estimated arrival</span>
      </div>
      <div className="table-scroll" tabIndex={0} role="group" aria-label="Checkpoint table, scrollable">
        <table>
          <thead>
            <tr>
              <th scope="col">Mile</th>
              <th scope="col">ETA (local)</th>
              <th scope="col">Wind</th>
              <th scope="col">Rain</th>
              <th scope="col">Snow</th>
              <th scope="col">Risk</th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((c) => (
              <tr key={c.mile}>
                <th scope="row">{Math.round(c.mile)}</th>
                <td>{formatDateTime(c.eta)}</td>
                <td>{formatReading(c.wind_mph, 1, 'mph')}</td>
                <td>{formatReading(c.rain_in_hr, 2, 'in/h')}</td>
                <td>{formatReading(c.snow_in_hr, 2, 'in/h')}</td>
                <td>
                  <RiskChip risk={c.risk} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
})
