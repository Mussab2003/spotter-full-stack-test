import type { Map as MapLibreMap, StyleSpecification } from 'maplibre-gl'
import type { LonLat } from '../../types'

export const MAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'
export const USA: [LonLat, LonLat] = [
  [-125, 25],
  [-66, 49],
]
const INK = '#101828'

/** Used when the background map cannot be downloaded, so the routes still appear. */
export const PLAIN_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#eaf0f4' } }],
}

/** Adds the empty route layers once. The hooks in this folder fill them. */
export function addRouteLayers(map: MapLibreMap) {
  const empty = { type: 'FeatureCollection', features: [] } as const
  map.addSource('routes', { type: 'geojson', data: { ...empty, features: [] } })
  map.addSource('checkpoints', { type: 'geojson', data: { ...empty, features: [] } })

  const line = {
    type: 'line',
    source: 'routes',
    layout: { 'line-cap': 'round', 'line-join': 'round' },
  } as const
  map.addLayer({ ...line, id: 'routes', paint: { 'line-color': '#7B8798', 'line-width': 4 } })
  map.addLayer({
    ...line,
    id: 'selected-casing',
    filter: ['==', ['get', 'id'], ''],
    paint: { 'line-color': '#FFFFFF', 'line-width': 10 },
  })
  map.addLayer({
    ...line,
    id: 'selected',
    filter: ['==', ['get', 'id'], ''],
    paint: { 'line-color': INK, 'line-width': 5 },
  })
  // A wide invisible line makes thin routes easy to click.
  map.addLayer({
    ...line,
    id: 'routes-hit',
    paint: { 'line-color': INK, 'line-opacity': 0, 'line-width': 22 },
  })
  map.addLayer({
    id: 'checkpoints',
    type: 'circle',
    source: 'checkpoints',
    paint: {
      'circle-color': ['get', 'color'],
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 3.5, 6, 5.5, 10, 8],
      'circle-stroke-color': '#FFFFFF',
      'circle-stroke-width': 2,
    },
  })
}
