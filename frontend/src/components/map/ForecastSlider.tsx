import { formatDateTime } from '../../lib/format'
import { LAST_HOUR } from '../../lib/heatField'

interface Props {
  /** ISO time of hour 0, the departure. */
  start: string
  hour: number
  onChange: (hour: number) => void
}

export function ForecastSlider({ start, hour, onChange }: Props) {
  const time = formatDateTime(start, hour)
  return (
    <div className="forecast">
      <div className="forecast-head">
        <label htmlFor="forecast-hour">
          Forecast <span className="forecast-time">· {time}</span>
        </label>
        <span className="forecast-actions">
          <span className="pill">{hour === 0 ? 'Departure' : `+${hour} h`}</span>
          <button type="button" className="secondary" onClick={() => onChange(0)} disabled={hour === 0}>
            Reset
          </button>
        </span>
      </div>
      <input
        id="forecast-hour"
        type="range"
        min={0}
        max={LAST_HOUR}
        step={1}
        value={hour}
        aria-valuetext={`${time}, ${hour} hours after departure`}
        onChange={(e) => onChange(Number(e.target.value))}
      />
      <div className="forecast-scale muted tiny" aria-hidden="true">
        {[0, 12, 24, 36, 48].map((h) => (
          <span key={h}>{h} h</span>
        ))}
      </div>
    </div>
  )
}
