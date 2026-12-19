/**
 * Offline sample trip for `npm run dev:sample` and the tests.
 * Risk levels are written by hand, because the server owns the real risk rules.
 * The sample ignores the cities and load weight that were entered.
 */
import { RISK_LEVELS } from '../lib/risk'
import type { Checkpoint, Heatmap, LonLat, Risk, Route, TripPlan, TripRequest } from '../types'

/** mile, wind mph, rain in/hr, snow in/hr, risk 0-4 */
type Reading = [mile: number, wind: number, rain: number, snow: number, risk: number]

interface SampleRoute {
  id: string
  name: string
  roads: string[]
  miles: number
  minutes: number
  geometry: LonLat[]
  weather: Reading[]
}

const ROUTES: SampleRoute[] = [
  {
    id: 'A',
    name: 'Via Amarillo',
    roads: ['US-287', 'I-25'],
    miles: 801,
    minutes: 762,
    geometry: [
      [-96.8, 32.78],
      [-97.33, 32.76],
      [-98.49, 33.91],
      [-100.2, 34.43],
      [-101.83, 35.2],
      [-102.51, 36.06],
      [-103.15, 36.45],
      [-104.44, 36.9],
      [-104.61, 38.25],
      [-104.82, 38.83],
      [-104.99, 39.74],
    ],
    weather: [
      [0, 8, 0, 0, 0],
      [100, 14, 0.05, 0, 0],
      [200, 22, 0.12, 0, 1],
      [300, 31, 0.08, 0, 1],
      [400, 38, 0, 0, 2],
      [500, 41, 0, 0, 2],
      [600, 33, 0, 0.3, 1],
      [700, 27, 0, 0.7, 1],
      [801, 18, 0, 0.9, 1],
    ],
  },
  {
    id: 'C',
    name: 'Via Albuquerque',
    roads: ['US-287', 'I-40', 'I-25'],
    miles: 892,
    minutes: 846,
    geometry: [
      [-96.8, 32.78],
      [-98.49, 33.91],
      [-100.2, 34.43],
      [-101.83, 35.2],
      [-103.72, 35.17],
      [-104.68, 34.94],
      [-106.65, 35.08],
      [-105.94, 35.6],
      [-105.22, 35.6],
      [-104.44, 36.9],
      [-104.61, 38.25],
      [-104.99, 39.74],
    ],
    weather: [
      [0, 8, 0, 0, 0],
      [150, 18, 0, 0, 0],
      [300, 27, 0, 0, 1],
      [450, 36, 0, 0.4, 2],
      [600, 39, 0, 1.1, 2],
      [750, 34, 0, 1.4, 2],
      [892, 20, 0, 0.8, 1],
    ],
  },
  {
    id: 'B',
    name: 'Via Wichita',
    roads: ['I-35', 'I-70', 'I-25'],
    miles: 780,
    minutes: 714,
    geometry: [
      [-96.8, 32.78],
      [-97.14, 33.6],
      [-97.52, 35.47],
      [-97.34, 37.69],
      [-97.61, 38.84],
      [-99.33, 38.88],
      [-101.71, 39.35],
      [-103.69, 39.26],
      [-104.99, 39.74],
    ],
    weather: [
      [0, 8, 0, 0, 0],
      [100, 16, 0.2, 0, 1],
      [200, 29, 0.45, 0, 2],
      [300, 40, 0.55, 0, 3],
      [400, 48, 0.3, 0, 4],
      [500, 46, 0, 0.2, 4],
      [600, 36, 0, 1.2, 2],
      [700, 30, 0, 1.8, 2],
      [780, 20, 0, 1.4, 2],
    ],
  },
]

function pointAt(line: LonLat[], fraction: number): LonLat {
  const lengths = [0]
  for (let i = 1; i < line.length; i++) {
    lengths.push(lengths[i - 1] + Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]))
  }
  const target = fraction * lengths[lengths.length - 1]
  let i = 1
  while (i < lengths.length - 1 && lengths[i] < target) i++
  const t = (target - lengths[i - 1]) / (lengths[i] - lengths[i - 1])
  return [
    line[i - 1][0] + (line[i][0] - line[i - 1][0]) * t,
    line[i - 1][1] + (line[i][1] - line[i - 1][1]) * t,
  ]
}

/** Adds minutes to a wall-clock time and labels it with the sample's fixed offset. */
function isoAfter(departure: string, minutes: number): string {
  const time = new Date(Date.parse(`${departure.slice(0, 16)}:00Z`) + minutes * 60_000)
  return `${time.toISOString().slice(0, 19)}-06:00`
}

function nearestReading(route: SampleRoute, mile: number): Reading {
  return route.weather.reduce((a, b) => (Math.abs(b[0] - mile) < Math.abs(a[0] - mile) ? b : a))
}

function buildRoute(sample: SampleRoute, request: TripRequest): Route {
  const marks: number[] = []
  for (let mile = 0; mile < sample.miles - 1; mile += request.checkpoint_miles) marks.push(mile)
  marks.push(sample.miles)

  const milesByRisk: Record<Risk, number> = {
    low: 0,
    moderate: 0,
    high: 0,
    severe: 0,
    no_travel: 0,
    unknown: 0,
  }
  let weighted = 0
  let worst = 0
  const checkpoints = marks.map((mile, i): Checkpoint => {
    const [, wind, rain, snow, level] = nearestReading(sample, mile)
    const [lon, lat] = pointAt(sample.geometry, mile / sample.miles)
    const owned = ((marks[i + 1] ?? mile) - (marks[i - 1] ?? mile)) / 2
    milesByRisk[RISK_LEVELS[level]] += owned
    weighted += level * owned
    worst = Math.max(worst, level)
    return {
      mile,
      lat,
      lon,
      eta: isoAfter(request.departure, (mile / sample.miles) * sample.minutes),
      wind_mph: wind,
      gust_mph: wind + 8,
      rain_in_hr: rain,
      snow_in_hr: snow,
      risk: RISK_LEVELS[level],
    }
  })
  const { weather: _weather, ...facts } = sample
  return {
    ...facts,
    arrival: isoAfter(request.departure, sample.minutes),
    average_risk: weighted / sample.miles,
    worst_risk: RISK_LEVELS[worst],
    miles_by_risk: milesByRisk,
    checkpoints,
  }
}

export function samplePlan(request: TripRequest): TripPlan {
  return {
    origin: { label: 'Dallas, TX', lat: 32.78, lon: -96.8 },
    destination: { label: 'Denver, CO', lat: 39.74, lon: -104.99 },
    departure: isoAfter(request.departure, 0),
    load_lb: request.load_lb,
    checkpoint_miles: request.checkpoint_miles,
    recommended_route_id: 'A',
    reason:
      'It has the fewest high-risk miles of the routes you can drive. It takes 0h 48m longer than the fastest route.',
    warnings: [],
    heatmap_points: [],
    routes: ROUTES.map((route) => buildRoute(route, request)),
  }
}

export function sampleHeatmap(plan: TripPlan): Heatmap {
  const points = ROUTES.flatMap((route, r) =>
    Array.from({ length: 30 }, (_, i) => {
      const fraction = i / 29
      const [lon, lat] = pointAt(route.geometry, fraction)
      // A storm crossing the corridor, strongest around hours 10 to 14.
      const risk = Array.from({ length: 49 }, (_, hour) => {
        const distance = Math.abs(fraction - hour / 30) * 5 + r * 0.4
        return Math.max(0, Math.min(4, Math.round(4 - distance * 1.6)))
      })
      return { lat, lon, risk }
    }),
  )
  return { start: plan.departure, points, warnings: [] }
}
