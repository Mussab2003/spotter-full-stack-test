import { LngLatBounds, type GeoJSONSource, type Map as MapLibreMap } from 'maplibre-gl'
import { useEffect } from 'react'
import { matchesMedia, prefersReducedMotion } from '../../lib/media'
import type { TripPlan } from '../../types'

/** Draws every route, frames the trip, and highlights the selected route. */
export function useRouteLines(
  map: MapLibreMap | null,
  plan: TripPlan | null,
  selectedId: string | null,
  onSelect: (id: string) => void,
) {
  useEffect(() => {
    if (!map) return
    const routes = plan?.routes ?? []
    map.getSource<GeoJSONSource>('routes')?.setData({
      type: 'FeatureCollection',
      features: routes.map((route) => ({
        type: 'Feature',
        properties: { id: route.id },
        geometry: { type: 'LineString', coordinates: route.geometry },
      })),
    })
    if (routes.length === 0) return
    const bounds = new LngLatBounds()
    for (const route of routes) for (const point of route.geometry) bounds.extend(point)
    map.fitBounds(bounds, { padding: framePadding(map), duration: prefersReducedMotion() ? 0 : 700 })
  }, [map, plan])

  useEffect(() => {
    if (!map) return
    map.setFilter('selected', ['==', ['get', 'id'], selectedId ?? ''])
    map.setFilter('selected-casing', ['==', ['get', 'id'], selectedId ?? ''])
  }, [map, selectedId])

  useEffect(() => {
    if (!map) return
    const subscriptions = [
      map.on('click', 'routes-hit', (event) => {
        // Checkpoints sit on top of the selected line and have their own popup.
        if (map.queryRenderedFeatures(event.point, { layers: ['checkpoints'] }).length > 0) return
        const id = event.features?.[0]?.properties.id
        if (id) onSelect(String(id))
      }),
      map.on('mouseenter', 'routes-hit', () => {
        map.getCanvas().style.cursor = 'pointer'
      }),
      map.on('mouseleave', 'routes-hit', () => {
        map.getCanvas().style.cursor = ''
      }),
    ]
    return () => subscriptions.forEach((subscription) => subscription.unsubscribe())
  }, [map, onSelect])
}

/** Keeps the trip clear of the place labels, and of the controls where they lie over the map. */
function framePadding(map: MapLibreMap) {
  const { clientWidth, clientHeight } = map.getContainer()
  const side = Math.max(56, clientWidth * 0.1)
  // This width matches map.css, which moves the controls off smaller maps.
  const [top, bottom] = matchesMedia('(min-width: 961px)') ? [110, 190] : [48, 80]
  // Padding must leave room for the trip itself on a short map.
  const scale = Math.min(1, (clientHeight * 0.6) / (top + bottom))
  return { top: top * scale, bottom: bottom * scale, left: side, right: side }
}
