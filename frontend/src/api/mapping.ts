/** The server's JSON, and how it becomes the shapes in `types.ts`. */
import { RISK_LEVELS } from '../lib/risk'
import type { Checkpoint, Heatmap, LatLon, LonLat, Risk, Route, Spacing, TripPlan } from '../types'

interface ServerTime {
  time: string
  zone: string
}

interface ServerPlace {
  name: string
  lat: number
  lon: number
}

export interface ServerRoute {
  id: string
  roads: string[]
  distance_miles: number
  duration_minutes: number
  arrival: ServerTime
  average_risk: number | null
  miles_by_risk: Record<Risk, number>
  geometry: [lat: number, lon: number][]
  checkpoints: (Omit<Checkpoint, 'eta' | 'risk'> & { eta: ServerTime; risk_level: number | null })[]
}

export interface ServerPlan {
  origin: ServerPlace
  destination: ServerPlace
  departure: ServerTime
  load_lb: number
  checkpoint_miles: Spacing
  recommendation: { route_id: string | null; reason: string }
  routes: ServerRoute[]
  heatmap_points: LatLon[]
  warnings: string[]
}

export interface ServerHeatmap {
  start: ServerTime
  points: { lat: number; lon: number; risk_level: (number | null)[] }[]
  warnings: string[]
}

const toRisk = (level: number | null): Risk => (level === null ? 'unknown' : RISK_LEVELS[level])

/** "Dallas, Texas, United States" reads better, and fits the map, as "Dallas, Texas". */
const toPlace = ({ name, lat, lon }: ServerPlace) => ({
  label: name.replace(/, United States$/, ''),
  lat,
  lon,
})

/** Names a route after its first road that no other route uses. */
function routeName(route: ServerRoute, routes: ServerRoute[]): string {
  const others = new Set(routes.filter((r) => r !== route).flatMap((r) => r.roads))
  const road = route.roads.find((r) => !others.has(r)) ?? route.roads[0]
  return road ? `Via ${road}` : 'Local roads'
}

function toRoute(route: ServerRoute, routes: ServerRoute[]): Route {
  const levels = route.checkpoints.flatMap((c) => (c.risk_level === null ? [] : [c.risk_level]))
  return {
    id: route.id,
    name: routeName(route, routes),
    roads: route.roads,
    miles: route.distance_miles,
    minutes: route.duration_minutes,
    arrival: route.arrival.time,
    average_risk: route.average_risk,
    worst_risk: toRisk(levels.length > 0 ? Math.max(...levels) : null),
    miles_by_risk: route.miles_by_risk,
    geometry: route.geometry.map(([lat, lon]): LonLat => [lon, lat]),
    checkpoints: route.checkpoints.map(({ eta, risk_level, ...rest }) => ({
      ...rest,
      eta: eta.time,
      risk: toRisk(risk_level),
    })),
  }
}

export function toTripPlan(data: ServerPlan): TripPlan {
  return {
    origin: toPlace(data.origin),
    destination: toPlace(data.destination),
    departure: data.departure.time,
    load_lb: data.load_lb,
    checkpoint_miles: data.checkpoint_miles,
    recommended_route_id: data.recommendation.route_id,
    reason: data.recommendation.reason,
    warnings: data.warnings,
    heatmap_points: data.heatmap_points,
    routes: data.routes.map((route) => toRoute(route, data.routes)),
  }
}

export function toHeatmap(data: ServerHeatmap): Heatmap {
  return {
    start: data.start.time,
    points: data.points.map(({ lat, lon, risk_level }) => ({ lat, lon, risk: risk_level })),
    warnings: data.warnings,
  }
}
