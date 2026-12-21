import { expect, type Page } from '@playwright/test'
import type { ServerHeatmap, ServerPlan, ServerRoute } from '../src/api/mapping'

const time = (hours: number) => {
  const at = new Date(Date.UTC(2026, 11, 20, 6) + hours * 3_600_000)
  return { time: `${at.toISOString().slice(0, 19)}-06:00`, zone: 'America/Chicago' }
}

const START = { lat: 32.78, lon: -96.8 }
const END = { lat: 39.74, lon: -104.99 }

/** A route that bends away from the straight line by `bend` degrees. */
function route(id: string, road: string, bend: number, level: number, count: number): ServerRoute {
  const points = Array.from({ length: count }, (_, i) => {
    const t = i / (count - 1)
    const lat = START.lat + (END.lat - START.lat) * t + Math.sin(t * Math.PI) * bend
    const lon = START.lon + (END.lon - START.lon) * t + Math.sin(t * Math.PI) * bend
    return { t, lat, lon }
  })
  return {
    id,
    roads: [road, 'I-25'],
    distance_miles: 800,
    duration_minutes: 760,
    arrival: time(12.7),
    average_risk: level,
    miles_by_risk: {
      low: 800 - level * 100,
      moderate: 0,
      high: 0,
      severe: 0,
      no_travel: level * 100,
      unknown: 0,
    },
    geometry: points.map(({ lat, lon }) => [lat, lon]),
    checkpoints: points.map(({ t, lat, lon }) => ({
      mile: t * 800,
      lat,
      lon,
      eta: time(t * 12.7),
      wind_mph: 12.3,
      gust_mph: null,
      rain_in_hr: 0.05,
      snow_in_hr: 0,
      risk_level: level,
    })),
  }
}

export const plan = (checkpoints = 17): ServerPlan => ({
  origin: { name: 'Dallas, Texas, United States', ...START },
  destination: { name: 'Denver, Colorado, United States', ...END },
  departure: time(0),
  load_lb: 38000,
  checkpoint_miles: 50,
  recommendation: { route_id: 'A', reason: 'It has the lowest average risk.' },
  routes: [
    route('A', 'US-287', 0.5, 0, checkpoints),
    route('B', 'I-35', 3, 0, checkpoints),
    route('C', 'I-40', -2, 4, checkpoints),
  ],
  heatmap_points: [[START.lat, START.lon]],
  warnings: ['Some weather came from a backup service.'],
})

export const heatmap = (): ServerHeatmap => ({
  start: time(0),
  points: plan(40).routes.flatMap((r, i) =>
    r.checkpoints.map(({ lat, lon }, j) => ({
      lat,
      lon,
      risk_level: Array.from({ length: 49 }, (_, hour) => Math.floor((hour + i + j) / 6) % 5),
    })),
  ),
  warnings: [],
})

/** Answers the API from fixtures and keeps the background map offline, so tests need no network. */
export async function openApp(page: Page, options: { plan?: ServerPlan } = {}) {
  await page.route('https://tiles.openfreemap.org/**', (request) => request.abort())
  await page.route('**/api/v1/trips/plan', (request) => request.fulfill({ json: options.plan ?? plan() }))
  await page.route('**/api/v1/trips/heatmap', (request) => request.fulfill({ json: heatmap() }))
  await page.route('**/api/v1/trips/places?*', (request) =>
    request.fulfill({
      json: { places: ['Austin, Texas', '1600 Pennsylvania Avenue Northwest, Washington, DC'] },
    }),
  )
  await page.goto('/')
}

export async function search(page: Page) {
  await page.getByRole('button', { name: 'Find safest route' }).click()
  await expect(page.getByRole('slider')).toBeVisible()
  await expect(page.locator('.route-tag')).toHaveCount(3)
}
