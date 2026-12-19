import { Marker, type Map as MapLibreMap } from 'maplibre-gl'
import { useEffect, useRef } from 'react'
import { formatDuration } from '../../lib/format'
import type { LonLat, Place, Route, TripPlan } from '../../types'

/** The origin, the destination, and one clickable tag per route. */
export function useMarkers(
  map: MapLibreMap | null,
  plan: TripPlan | null,
  selectedId: string | null,
  onSelect: (id: string) => void,
) {
  const tags = useRef(new Map<string, HTMLButtonElement>())

  useEffect(() => {
    if (!map || !plan || plan.routes.length === 0) return
    const currentTags = tags.current
    const markers = plan.routes.map((route) => {
      const button = document.createElement('button')
      button.type = 'button'
      button.className = 'route-tag'
      button.textContent = `${route.id} · ${formatDuration(route.minutes)}`
      button.addEventListener('click', (event) => {
        event.stopPropagation()
        onSelect(route.id)
      })
      currentTags.set(route.id, button)
      const marker = new Marker({ element: button }).setLngLat(tagPosition(route, plan.routes)).addTo(map)
      // Set last, because MapLibre gives every marker the label "Map marker". It begins with
      // the visible text so that voice control can find it.
      button.setAttribute('aria-label', `${button.textContent}, ${route.name}`)
      return marker
    })
    markers.push(endpoint(map, 'origin', plan.origin), endpoint(map, 'destination', plan.destination))
    return () => {
      markers.forEach((marker) => marker.remove())
      currentTags.clear()
    }
  }, [map, plan, onSelect])

  useEffect(() => {
    for (const [id, button] of tags.current) button.setAttribute('aria-pressed', String(id === selectedId))
  }, [map, plan, selectedId])
}

function endpoint(map: MapLibreMap, kind: 'origin' | 'destination', place: Place): Marker {
  const element = document.createElement('div')
  element.className = `endpoint endpoint--${kind}`
  const label = document.createElement('span')
  label.textContent = place.label
  element.append(label)
  return new Marker({ element }).setLngLat([place.lon, place.lat]).addTo(map)
}

/** The mid-route checkpoint farthest from the other routes, so tags don't cover each other. */
function tagPosition(route: Route, routes: Route[]): LonLat {
  const others = routes.filter((r) => r !== route).flatMap((r) => r.checkpoints)
  const middle = route.checkpoints.filter((c) => c.mile > route.miles * 0.2 && c.mile < route.miles * 0.8)
  let best = middle[0] ?? route.checkpoints[Math.floor(route.checkpoints.length / 2)]
  let bestDistance = -1
  for (const candidate of middle) {
    let distance = Infinity
    for (const other of others) {
      distance = Math.min(distance, Math.hypot(other.lat - candidate.lat, other.lon - candidate.lon))
    }
    if (distance > bestDistance) {
      best = candidate
      bestDistance = distance
    }
  }
  return [best.lon, best.lat]
}
