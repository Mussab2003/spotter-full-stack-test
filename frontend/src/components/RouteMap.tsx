import type { FeatureCollection } from 'geojson'
import {
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
  type CanvasSource,
  type GeoJSONSource,
  type MapLayerMouseEvent,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useMemo, useRef, useState } from 'react'
import { formatDateTime, formatDuration, formatReading } from '../lib/format'
import { buildHeatField, paintHeatField, type HeatField } from '../lib/heatField'
import { RISK_STYLE } from '../lib/risk'
import type { Checkpoint, Heatmap, LonLat, Route, TripPlan } from '../types'

setWorkerUrl(workerUrl)

const MAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'
const EMPTY: FeatureCollection = { type: 'FeatureCollection', features: [] }
const USA: [LonLat, LonLat] = [[-125, 25], [-66, 49]]
const INK = '#101828'

interface Props {
  plan: TripPlan | null
  selectedId: string | null
  onSelect: (id: string) => void
  /** Null hides the heatmap. */
  heatmap: Heatmap | null
  hour: number
}

/** A thin React wrapper: each hook pushes one kind of change into MapLibre. */
export function RouteMap({ plan, selectedId, onSelect, heatmap, hour }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<MapLibreMap | null>(null)
  const [unsupported, setUnsupported] = useState(false)

  useEffect(() => {
    let instance: MapLibreMap
    try {
      instance = new MapLibreMap({
        container: container.current!,
        style: MAP_STYLE,
        bounds: USA,
        dragRotate: false,
        pitchWithRotate: false,
        attributionControl: { compact: true },
        cooperativeGestures: true, // the page still scrolls when the pointer is over the map
      })
    } catch {
      // oxlint-disable-next-line react/set-state-in-effect -- only known once the map is created
      setUnsupported(true) // no WebGL; the cards and table still work
      return
    }
    instance.touchZoomRotate.disableRotation()
    instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    instance.on('load', () => {
      addRouteLayers(instance)
      setMap(instance)
    })
    return () => {
      setMap(null)
      instance.remove()
    }
  }, [])

  useRouteLines(map, plan, onSelect)
  useSelection(map, plan, selectedId)
  useMarkers(map, plan, selectedId, onSelect)
  useHeatLayer(map, heatmap, hour)

  return (
    <>
      <div ref={container} className="map-canvas" />
      {unsupported && (
        <p className="map-message">This browser cannot draw the map. All route details are still listed.</p>
      )}
    </>
  )
}

function addRouteLayers(map: MapLibreMap) {
  map.addSource('routes', { type: 'geojson', data: EMPTY })
  map.addSource('checkpoints', { type: 'geojson', data: EMPTY })
  const layout = { 'line-cap': 'round', 'line-join': 'round' } as const
  map.addLayer({
    id: 'routes', type: 'line', source: 'routes', layout,
    paint: { 'line-color': '#7B8798', 'line-width': 4 },
  })
  map.addLayer({
    id: 'selected-casing', type: 'line', source: 'routes', layout, filter: ['==', ['get', 'id'], ''],
    paint: { 'line-color': '#FFFFFF', 'line-width': 10 },
  })
  map.addLayer({
    id: 'selected', type: 'line', source: 'routes', layout, filter: ['==', ['get', 'id'], ''],
    paint: { 'line-color': INK, 'line-width': 5 },
  })
  // A wide invisible line makes thin routes easy to click.
  map.addLayer({
    id: 'routes-hit', type: 'line', source: 'routes', layout,
    paint: { 'line-color': INK, 'line-opacity': 0, 'line-width': 22 },
  })
  map.addLayer({
    id: 'checkpoints', type: 'circle', source: 'checkpoints',
    paint: {
      'circle-color': ['get', 'color'],
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 3.5, 6, 5.5, 10, 8],
      'circle-stroke-color': '#FFFFFF',
      'circle-stroke-width': 2,
    },
  })
}

function useRouteLines(map: MapLibreMap | null, plan: TripPlan | null, onSelect: (id: string) => void) {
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
    const width = map.getContainer().clientWidth
    const side = Math.max(60, width * 0.1)
    map.fitBounds(bounds, {
      // Keeps the trip clear of the legend above and the forecast bar below.
      padding: { top: width < 560 ? 170 : 125, bottom: 205, left: side, right: side },
      duration: prefersReducedMotion() ? 0 : 700,
    })
  }, [map, plan])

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

function useSelection(map: MapLibreMap | null, plan: TripPlan | null, selectedId: string | null) {
  useEffect(() => {
    if (!map) return
    const route = plan?.routes.find((r) => r.id === selectedId)
    map.setFilter('selected', ['==', ['get', 'id'], selectedId ?? ''])
    map.setFilter('selected-casing', ['==', ['get', 'id'], selectedId ?? ''])
    map.getSource<GeoJSONSource>('checkpoints')?.setData({
      type: 'FeatureCollection',
      features: (route?.checkpoints ?? []).map((c, index) => ({
        type: 'Feature',
        properties: { index, color: RISK_STYLE[c.risk].color },
        geometry: { type: 'Point', coordinates: [c.lon, c.lat] },
      })),
    })
    if (!route) return

    const popup = new Popup({ closeButton: false, offset: 12, maxWidth: '260px' })
    const show = (event: MapLayerMouseEvent) => {
      const checkpoint = route.checkpoints[event.features?.[0]?.properties.index]
      if (!checkpoint) return
      popup.setLngLat([checkpoint.lon, checkpoint.lat]).setDOMContent(popupContent(checkpoint)).addTo(map)
    }
    const subscriptions = [
      map.on('mousemove', 'checkpoints', show),
      map.on('click', 'checkpoints', show), // touch screens have no hover
      map.on('mouseleave', 'checkpoints', () => {
        popup.remove()
      }),
    ]
    return () => {
      subscriptions.forEach((subscription) => subscription.unsubscribe())
      popup.remove()
    }
  }, [map, plan, selectedId])
}

function popupContent(c: Checkpoint): HTMLElement {
  const box = document.createElement('div')
  const title = document.createElement('strong')
  title.textContent = `Mile ${Math.round(c.mile)} · ${RISK_STYLE[c.risk].label}`
  box.append(title)
  for (const text of [
    formatDateTime(c.eta),
    `Wind ${formatReading(c.wind_mph, 1, 'mph')} (gusts ${formatReading(c.gust_mph, 0, 'mph')})`,
    `Rain ${formatReading(c.rain_in_hr, 2, 'in/h')} · Snow ${formatReading(c.snow_in_hr, 2, 'in/h')}`,
  ]) {
    const line = document.createElement('div')
    line.textContent = text
    box.append(line)
  }
  return box
}

function useMarkers(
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
      button.setAttribute('aria-label', `Select route ${route.id} ${route.name}`)
      return marker
    })
    for (const kind of ['origin', 'destination'] as const) {
      const place = plan[kind]
      const element = document.createElement('div')
      element.className = `endpoint endpoint--${kind}`
      const label = document.createElement('span')
      label.textContent = place.label
      element.append(label)
      markers.push(new Marker({ element }).setLngLat([place.lon, place.lat]).addTo(map))
    }
    return () => {
      markers.forEach((marker) => marker.remove())
      currentTags.clear()
    }
  }, [map, plan, onSelect])

  useEffect(() => {
    for (const [id, button] of tags.current) button.setAttribute('aria-pressed', String(id === selectedId))
  }, [map, plan, selectedId])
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

const EASE_MS = 180

function useHeatLayer(map: MapLibreMap | null, heatmap: Heatmap | null, hour: number) {
  const field = useMemo(() => (heatmap ? buildHeatField(heatmap.points) : null), [heatmap])
  const draw = useRef<((hour: number) => void) | null>(null)
  const shownHour = useRef(hour)

  useEffect(() => {
    if (!map || !field) return
    draw.current = addHeatLayer(map, field)
    draw.current(shownHour.current)
    return () => {
      draw.current = null
      // On unmount the map is already gone, along with its layers.
      if (!map.style) return
      map.removeLayer('heat')
      map.removeSource('heat')
    }
  }, [map, field])

  // Glide between hours instead of jumping, with at most one redraw per frame.
  useEffect(() => {
    const from = shownHour.current
    if (from === hour) return
    const started = performance.now()
    const duration = prefersReducedMotion() ? 0 : EASE_MS
    let frame = requestAnimationFrame(function step(now) {
      const t = duration === 0 ? 1 : Math.min(1, Math.max(0, (now - started) / duration))
      shownHour.current = t === 1 ? hour : from + (hour - from) * t
      draw.current?.(shownHour.current)
      if (t < 1) frame = requestAnimationFrame(step)
    })
    return () => cancelAnimationFrame(frame)
  }, [hour])
}

function addHeatLayer(map: MapLibreMap, field: HeatField): (hour: number) => void {
  const canvas = document.createElement('canvas')
  canvas.width = field.width
  canvas.height = field.height
  const context = canvas.getContext('2d')!
  const image = context.createImageData(field.width, field.height)
  map.addSource('heat', { type: 'canvas', canvas, coordinates: field.corners, animate: false })
  map.addLayer({ id: 'heat', type: 'raster', source: 'heat', paint: { 'raster-fade-duration': 0 } }, 'routes')
  const source = map.getSource<CanvasSource>('heat')!
  return (hour) => {
    paintHeatField(field, hour, image.data)
    context.putImageData(image, 0, 0)
    // A static canvas source uploads its pixels once each time it is played.
    source.play()
    source.pause()
    map.triggerRepaint()
  }
}

function prefersReducedMotion(): boolean {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}
