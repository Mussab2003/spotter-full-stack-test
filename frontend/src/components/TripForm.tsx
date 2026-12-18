import { useState, type FormEvent } from 'react'
import type { ApiError } from '../api/client'
import { tomorrowMorning } from '../lib/format'
import { loadRuleHint } from '../lib/risk'
import type { Spacing, TripRequest } from '../types'

const SPACINGS: Spacing[] = [10, 25, 50]
const USUAL_LIMIT_LB = 80_000

interface Fields {
  origin: string
  destination: string
  departure: string
  weight: string
  spacing: Spacing
}

type FieldErrors = Partial<Record<keyof TripRequest, string>>

interface Props {
  /** The request behind the results on screen, used to say when they are out of date. */
  submitted: TripRequest | null
  loading: boolean
  error: ApiError | null
  onSubmit: (request: TripRequest) => void
}

function toRequest(fields: Fields): TripRequest {
  return {
    origin: fields.origin.trim(),
    destination: fields.destination.trim(),
    departure: fields.departure,
    load_lb: Number(fields.weight),
    checkpoint_miles: fields.spacing,
  }
}

function validate(request: TripRequest): FieldErrors {
  const errors: FieldErrors = {}
  if (!request.origin) errors.origin = 'Enter where the trip starts.'
  if (!request.destination) errors.destination = 'Enter where the trip ends.'
  if (request.origin && request.origin.toLowerCase() === request.destination.toLowerCase()) {
    errors.destination = 'Choose a destination different from the origin.'
  }
  if (!request.departure) errors.departure = 'Choose a departure date and time.'
  if (!(request.load_lb > 0)) errors.load_lb = 'Enter a load weight above 0 lb.'
  return errors
}

export function TripForm({ submitted, loading, error, onSubmit }: Props) {
  const [fields, setFields] = useState<Fields>(() => ({
    origin: 'Dallas, TX',
    destination: 'Denver, CO',
    departure: tomorrowMorning(),
    weight: '38000',
    spacing: 50,
  }))
  const [showErrors, setShowErrors] = useState(false)

  const request = toRequest(fields)
  const changed = submitted !== null && JSON.stringify(request) !== JSON.stringify(submitted)

  const errors: FieldErrors = showErrors ? validate(request) : {}
  // A server complaint about a field stays until something is edited.
  if (error?.field && !changed) errors[error.field as keyof TripRequest] = error.message

  const set = <K extends keyof Fields>(key: K, value: Fields[K]) =>
    setFields((current) => ({ ...current, [key]: value }))

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    setShowErrors(true)
    if (Object.keys(validate(request)).length === 0) onSubmit(request)
  }

  const describe = (key: keyof TripRequest) => ({
    'aria-invalid': errors[key] !== undefined,
    'aria-describedby': errors[key] ? `${key}-error` : undefined,
  })
  const message = (key: keyof TripRequest) =>
    errors[key] && (
      <p id={`${key}-error`} className="field-error" role="alert">
        {errors[key]}
      </p>
    )

  return (
    <form className="card trip-form" aria-label="Trip details" onSubmit={handleSubmit} noValidate>
      <h1>Plan your trip</h1>

      <div className="place-fields">
        <div className="place-field">
          <span className="origin-mark" aria-hidden="true" />
          <div className="field-body">
            <label htmlFor="origin">Origin</label>
            <input
              id="origin"
              type="text"
              autoComplete="off"
              placeholder="City, state or address"
              value={fields.origin}
              onChange={(e) => set('origin', e.target.value)}
              {...describe('origin')}
            />
          </div>
        </div>
        <div className="place-field">
          <span className="destination-mark" aria-hidden="true" />
          <div className="field-body">
            <label htmlFor="destination">Destination</label>
            <input
              id="destination"
              type="text"
              autoComplete="off"
              placeholder="City, state or address"
              value={fields.destination}
              onChange={(e) => set('destination', e.target.value)}
              {...describe('destination')}
            />
          </div>
        </div>
      </div>
      {message('origin')}
      {message('destination')}

      <div className="field-row">
        <div className="field field--wide">
          <label htmlFor="departure">Departure (origin local time)</label>
          <input
            id="departure"
            type="datetime-local"
            value={fields.departure}
            onChange={(e) => set('departure', e.target.value)}
            {...describe('departure')}
          />
        </div>
        <div className="field">
          <label htmlFor="weight">Load weight</label>
          <div className="with-unit">
            <input
              id="weight"
              type="number"
              inputMode="numeric"
              min="1"
              step="any"
              value={fields.weight}
              onChange={(e) => set('weight', e.target.value)}
              aria-invalid={errors.load_lb !== undefined}
              aria-describedby={errors.load_lb ? 'weight-hint load_lb-error' : 'weight-hint'}
            />
            <span className="muted">lb</span>
          </div>
        </div>
      </div>
      {message('departure')}
      {message('load_lb')}

      <p id="weight-hint" className="hint">
        {loadRuleHint(request.load_lb)}
        {request.load_lb > USUAL_LIMIT_LB && (
          <strong> Loads above 80,000 lb exceed the usual US gross limit. Check this weight.</strong>
        )}
      </p>

      <fieldset className="spacing">
        <legend>Weather checkpoint spacing</legend>
        <div className="segmented">
          {SPACINGS.map((miles) => (
            <button
              key={miles}
              type="button"
              aria-pressed={fields.spacing === miles}
              onClick={() => set('spacing', miles)}
            >
              {miles} mi
            </button>
          ))}
        </div>
      </fieldset>
      {message('checkpoint_miles')}

      <button type="submit" className="primary" disabled={loading}>
        {loading ? 'Finding routes…' : 'Find safest route'}
      </button>
      {changed && !loading && (
        <p className="stale" role="status">
          Trip details changed. Search again to update the results.
        </p>
      )}
    </form>
  )
}
