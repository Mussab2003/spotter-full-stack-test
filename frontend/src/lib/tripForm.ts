import type { Spacing, TripRequest } from '../types'
import { tomorrowMorning } from './format'

export const SPACINGS: readonly Spacing[] = [10, 25, 50]
export const USUAL_LIMIT_LB = 80_000
const MAX_PLACE_LENGTH = 200 // the server's limit

/** What is typed in the form. The weight stays text so it can be empty while editing. */
export type TripFields = Omit<TripRequest, 'load_lb'> & { load_lb: string }
export type FieldErrors = Partial<Record<keyof TripRequest, string>>

export function defaultFields(): TripFields {
  return {
    origin: 'Dallas, TX',
    destination: 'Denver, CO',
    departure: tomorrowMorning(),
    load_lb: '38000',
    checkpoint_miles: 50,
  }
}

export function toRequest(fields: TripFields): TripRequest {
  return {
    ...fields,
    origin: fields.origin.trim(),
    destination: fields.destination.trim(),
    load_lb: Number(fields.load_lb),
  }
}

function placeError(place: string, whenEmpty: string): string | undefined {
  if (!place) return whenEmpty
  if (place.length === 1) return 'Enter a full place name, such as Dallas, TX.'
  if (place.length > MAX_PLACE_LENGTH) return `Use at most ${MAX_PLACE_LENGTH} characters.`
}

/** Catches simple slips without a round trip. The server checks everything again. */
export function validate(request: TripRequest): FieldErrors {
  const errors: FieldErrors = {}
  const origin = placeError(request.origin, 'Enter where the trip starts.')
  if (origin) errors.origin = origin
  const destination = placeError(request.destination, 'Enter where the trip ends.')
  if (destination) errors.destination = destination
  else if (request.origin.toLowerCase() === request.destination.toLowerCase()) {
    errors.destination = 'Choose a destination different from the origin.'
  }
  if (!request.departure) errors.departure = 'Choose a departure date and time.'
  if (!(request.load_lb > 0)) errors.load_lb = 'Enter a load weight above 0 lb.'
  return errors
}

export function isSameTrip(a: TripRequest, b: TripRequest): boolean {
  return (Object.keys(a) as (keyof TripRequest)[]).every((key) => a[key] === b[key])
}
