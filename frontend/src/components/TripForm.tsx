import { useEffect, useRef, useState, type SubmitEvent } from 'react'
import type { ApiError } from '../api/client'
import { loadRuleHint } from '../lib/risk'
import {
  defaultFields,
  isSameTrip,
  SPACINGS,
  toRequest,
  USUAL_LIMIT_LB,
  validate,
  type FieldErrors,
  type TripFields,
} from '../lib/tripForm'
import type { TripRequest } from '../types'

interface Props {
  /** The request behind the results on screen, used to say when they are out of date. */
  submitted: TripRequest | null
  loading: boolean
  error: ApiError | null
  onSubmit: (request: TripRequest) => void
}

export function TripForm({ submitted, loading, error, onSubmit }: Props) {
  const form = useRef<HTMLFormElement>(null)
  const [fields, setFields] = useState(defaultFields)
  const [showErrors, setShowErrors] = useState(false)

  const request = toRequest(fields)
  const changed = submitted !== null && !isSameTrip(request, submitted)

  const errors: FieldErrors = showErrors ? validate(request) : {}
  // A server complaint about a field stays until something is edited.
  if (error?.field && !changed) errors[error.field as keyof TripRequest] = error.message

  const focusField = (name: string) => form.current?.querySelector<HTMLElement>(`[name="${name}"]`)?.focus()

  // On a phone the field may be off screen by the time the server answers.
  useEffect(() => {
    if (error?.field) focusField(error.field)
  }, [error])

  const set = <K extends keyof TripFields>(key: K, value: TripFields[K]) =>
    setFields((current) => ({ ...current, [key]: value }))

  const handleSubmit = (event: SubmitEvent) => {
    event.preventDefault()
    setShowErrors(true)
    const [firstInvalid] = Object.keys(validate(request))
    if (firstInvalid) focusField(firstInvalid)
    else onSubmit(request)
  }

  /** The attributes every text input shares. */
  const bind = (key: Exclude<keyof TripFields, 'checkpoint_miles'>, hintId?: string) => ({
    id: key,
    name: key,
    value: fields[key],
    onChange: (event: { target: HTMLInputElement }) => set(key, event.target.value),
    'aria-invalid': errors[key] !== undefined,
    'aria-describedby': [hintId, errors[key] && `${key}-error`].filter(Boolean).join(' ') || undefined,
  })
  const message = (key: keyof TripRequest) =>
    errors[key] && (
      <p id={`${key}-error`} className="field-error" role="alert">
        {errors[key]}
      </p>
    )

  return (
    <form ref={form} className="card trip-form" aria-label="Trip details" onSubmit={handleSubmit} noValidate>
      <h1>Plan your trip</h1>

      <div className="place-fields">
        <div className="place-field">
          <span className="origin-mark" aria-hidden="true" />
          <div className="field-body">
            <label htmlFor="origin">Origin</label>
            <input type="text" autoComplete="off" placeholder="City, state or address" {...bind('origin')} />
          </div>
        </div>
        <div className="place-field">
          <span className="destination-mark" aria-hidden="true" />
          <div className="field-body">
            <label htmlFor="destination">Destination</label>
            <input
              type="text"
              autoComplete="off"
              placeholder="City, state or address"
              {...bind('destination')}
            />
          </div>
        </div>
      </div>
      {message('origin')}
      {message('destination')}

      <div className="field-row">
        <div className="field field--wide">
          <label htmlFor="departure">Departure (origin local time)</label>
          <input type="datetime-local" {...bind('departure')} />
        </div>
        <div className="field">
          <label htmlFor="load_lb">Load weight</label>
          <div className="with-unit">
            <input type="number" inputMode="numeric" min="1" step="any" {...bind('load_lb', 'load-hint')} />
            <span className="muted">lb</span>
          </div>
        </div>
      </div>
      {message('departure')}
      {message('load_lb')}

      <p id="load-hint" className="hint">
        {loadRuleHint(request.load_lb)}
        {request.load_lb > USUAL_LIMIT_LB && (
          <strong> Loads above 80,000 lb exceed the usual US gross limit. Check this weight.</strong>
        )}
      </p>

      <fieldset>
        <legend>Weather checkpoint spacing</legend>
        <div className="segmented">
          {SPACINGS.map((miles) => (
            <label key={miles}>
              <input
                type="radio"
                name="checkpoint_miles"
                value={miles}
                checked={fields.checkpoint_miles === miles}
                onChange={() => set('checkpoint_miles', miles)}
              />
              {miles} mi
            </label>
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
