import { beforeEach, expect, it, vi } from 'vitest'
import type { LatLon, TripRequest } from '../types'
import { fetchHeatmap, planTrip } from './client'
import { toTripPlan, type ServerPlan, type ServerRoute } from './mapping'

const request: TripRequest = {
  origin: 'Dallas',
  destination: 'Denver',
  departure: '2026-12-20T06:00',
  load_lb: 38000,
  checkpoint_miles: 50,
}
const time = (value: string) => ({ time: value, zone: 'America/Chicago' })

const route = (id: string, roads: string[]): ServerRoute => ({
  id,
  roads,
  distance_miles: 100,
  duration_minutes: 95,
  arrival: time('2026-12-20T07:35-06:00'),
  average_risk: 2,
  miles_by_risk: { low: 0, moderate: 0, high: 0, severe: 0, no_travel: 50, unknown: 50 },
  geometry: [
    [32.78, -96.8],
    [39.74, -104.99],
  ],
  checkpoints: [
    {
      mile: 0,
      lat: 32.78,
      lon: -96.8,
      eta: time('2026-12-20T06:00-06:00'),
      wind_mph: 60,
      gust_mph: 70,
      rain_in_hr: 0,
      snow_in_hr: 0,
      risk_level: 4,
    },
    {
      mile: 100,
      lat: 39.74,
      lon: -104.99,
      eta: time('2026-12-20T07:35-06:00'),
      wind_mph: null,
      gust_mph: null,
      rain_in_hr: 0,
      snow_in_hr: 0,
      risk_level: null,
    },
  ],
})
const serverPlan: ServerPlan = {
  origin: { name: 'Dallas, Texas, United States', lat: 32.78, lon: -96.8 },
  destination: { name: 'Denver, Colorado', lat: 39.74, lon: -104.99 },
  departure: time('2026-12-20T06:00-06:00'),
  load_lb: 38000,
  checkpoint_miles: 50,
  recommendation: { route_id: 'A', reason: 'Because.' },
  warnings: [],
  heatmap_points: [],
  routes: [route('A', ['I-35', 'US-287']), route('B', ['I-35', 'I-70'])],
}

const fetchMock = vi.fn()
const respond = (body: string, status = 200) => fetchMock.mockResolvedValue(new Response(body, { status }))
const signal = new AbortController().signal

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
})

it('maps the server plan to the shape the app uses', async () => {
  respond(JSON.stringify(serverPlan))
  const plan = await planTrip(request, signal)
  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual(request)
  expect(plan.origin.label).toBe('Dallas, Texas')
  expect(plan.routes.map((r) => r.name)).toEqual(['Via US-287', 'Via I-70'])
  expect(plan.routes[0].geometry[0]).toEqual([-96.8, 32.78]) // the map wants longitude first
  expect(plan.routes[0].checkpoints.map((c) => c.risk)).toEqual(['no_travel', 'unknown'])
  expect(plan.routes[0].worst_risk).toBe('no_travel')
})

it('keeps missing heatmap hours as null', async () => {
  respond(
    JSON.stringify({
      start: time('2026-12-20T06:00-06:00'),
      points: [{ lat: 1, lon: 2, risk_level: [0, null] }],
      warnings: [],
    }),
  )
  const plan = { ...toTripPlan(serverPlan), heatmap_points: [[1, 2]] as LatLon[] }
  expect((await fetchHeatmap(plan, signal)).points[0].risk).toEqual([0, null])
  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
    points: [[1, 2]],
    departure: '2026-12-20T06:00-06:00',
    load_lb: 38000,
  })
})

it('passes on the server message and field', async () => {
  respond(JSON.stringify({ error: { message: 'No place found.', field: 'origin' } }), 400)
  await expect(planTrip(request, signal)).rejects.toMatchObject({
    message: 'No place found.',
    field: 'origin',
    retryable: false,
  })
})

it('gives a readable message for a proxy error page or no connection', async () => {
  respond('<html>Bad gateway</html>', 502)
  await expect(planTrip(request, signal)).rejects.toThrow('The server had a problem')
  fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
  await expect(planTrip(request, signal)).rejects.toThrow('Could not reach the server')
})

it('explains a timeout, but passes a cancelled search through untouched', async () => {
  fetchMock.mockRejectedValue(new DOMException('timed out', 'TimeoutError'))
  await expect(planTrip(request, signal)).rejects.toThrow('took too long')
  const cancelled = new DOMException('cancelled', 'AbortError')
  fetchMock.mockRejectedValue(cancelled)
  await expect(planTrip(request, AbortSignal.abort())).rejects.toBe(cancelled)
})
