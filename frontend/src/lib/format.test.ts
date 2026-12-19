import { describe, expect, it } from 'vitest'
import {
  formatArrival,
  formatDateTime,
  formatDuration,
  formatMiles,
  formatReading,
  tomorrowMorning,
} from './format'

describe('times', () => {
  it('shows the local clock of the place, whatever the browser time zone', () => {
    expect(formatDateTime('2026-12-20T06:00:00-06:00')).toBe('Sun 20 Dec · 6:00 AM')
    expect(formatDateTime('2026-12-20T06:00:00+05:00')).toBe('Sun 20 Dec · 6:00 AM')
  })
  it('handles noon, midnight and the year end', () => {
    expect(formatDateTime('2026-12-31T12:05:00-06:00')).toBe('Thu 31 Dec · 12:05 PM')
    expect(formatDateTime('2026-12-31T20:00:00-06:00', 4)).toBe('Fri 1 Jan · 12:00 AM')
  })
  it('adds the weekday only when arriving on another day', () => {
    expect(formatArrival('2026-12-20T18:42:00-07:00', '2026-12-20T06:00:00-06:00')).toBe('6:42 PM')
    expect(formatArrival('2026-12-21T01:00:00-07:00', '2026-12-20T06:00:00-06:00')).toBe('Mon 1:00 AM')
  })
  it('defaults to tomorrow morning', () => {
    expect(tomorrowMorning(new Date(2026, 11, 31, 23, 20))).toBe('2027-01-01T06:00')
  })
})

describe('numbers', () => {
  it('rounds minutes before splitting, so 60m never appears', () => {
    expect(formatDuration(119.7)).toBe('2h 00m')
  })
  it('never hides a short hazard', () => {
    expect(formatMiles(0.2)).toBe('1')
    expect(formatMiles(0)).toBe('0')
  })
  it('marks a missing reading instead of showing zero', () => {
    expect(formatReading(null, 1, 'mph')).toBe('–')
    expect(formatReading(0, 2, 'in/h')).toBe('0.00 in/h')
  })
})
