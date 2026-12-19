/** The shapes the app works with. `api/client.ts` is the only place that talks to the server. */

export type Risk = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel' | 'unknown'

/** The order the server uses. */
export type LatLon = [lat: number, lon: number]

/** The order the map uses. */
export type LonLat = [lon: number, lat: number]

export type Spacing = 10 | 25 | 50

export interface TripRequest {
  origin: string
  destination: string
  /** Wall-clock time at the origin, `YYYY-MM-DDTHH:mm`. */
  departure: string
  load_lb: number
  checkpoint_miles: Spacing
}

export interface Place {
  label: string
  lat: number
  lon: number
}

export interface Checkpoint {
  mile: number
  lat: number
  lon: number
  /** ISO time with the local UTC offset at this checkpoint. */
  eta: string
  wind_mph: number | null
  gust_mph: number | null
  rain_in_hr: number | null
  snow_in_hr: number | null
  risk: Risk
}

export interface Route {
  id: string
  name: string
  roads: string[]
  miles: number
  minutes: number
  arrival: string
  average_risk: number | null
  worst_risk: Risk
  miles_by_risk: Record<Risk, number>
  geometry: LonLat[]
  checkpoints: Checkpoint[]
}

export interface TripPlan {
  origin: Place
  destination: Place
  departure: string
  load_lb: number
  checkpoint_miles: Spacing
  recommended_route_id: string | null
  reason: string
  warnings: string[]
  /** Where to ask for the heatmap. */
  heatmap_points: LatLon[]
  /** Best route first. */
  routes: Route[]
}

export interface HeatmapPoint {
  lat: number
  lon: number
  /** Risk 0-4 for each hour after departure; null where there is no forecast. */
  risk: (number | null)[]
}

export interface Heatmap {
  start: string
  points: HeatmapPoint[]
  warnings: string[]
}
