/**
 * Times arrive as ISO strings carrying the local offset of the place they refer to.
 * They are shown as that local clock, never converted to the browser's time zone.
 */
const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

const pad = (n: number) => String(n).padStart(2, '0')

/** The local clock reading of an ISO string, held in a Date's UTC fields. */
function wallClock(iso: string): Date {
  return new Date(`${iso.slice(0, 16)}:00Z`)
}

function clock(date: Date): string {
  const hours = date.getUTCHours()
  return `${hours % 12 || 12}:${pad(date.getUTCMinutes())} ${hours >= 12 ? 'PM' : 'AM'}`
}

export function formatDateTime(iso: string, plusHours = 0): string {
  const date = wallClock(iso)
  date.setUTCHours(date.getUTCHours() + plusHours)
  return `${DAYS[date.getUTCDay()]} ${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]} · ${clock(date)}`
}

/** Clock time, with the weekday added when it is not the same day as `reference`. */
export function formatArrival(iso: string, reference: string): string {
  const date = wallClock(iso)
  const sameDay = iso.slice(0, 10) === reference.slice(0, 10)
  return sameDay ? clock(date) : `${DAYS[date.getUTCDay()]} ${clock(date)}`
}

export function formatDuration(minutes: number): string {
  const total = Math.round(minutes)
  return `${Math.floor(total / 60)}h ${pad(total % 60)}m`
}

/** Whole miles, but a short hazard is never rounded down to 0. */
export function formatMiles(miles: number): string {
  return (miles > 0 ? Math.max(1, Math.round(miles)) : 0).toLocaleString('en-US')
}

export function formatReading(value: number | null, digits: number, unit = ''): string {
  return value === null ? '–' : `${value.toFixed(digits)} ${unit}`.trimEnd()
}

/**
 * Tomorrow at 6 AM, as a `datetime-local` value. Safely in the future at any origin,
 * which the next hour on this device might not be.
 */
export function tomorrowMorning(now = new Date()): string {
  const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1)
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T06:00`
}
