import type { CanvasSource, Map as MapLibreMap } from 'maplibre-gl'
import { useEffect, useMemo, useRef } from 'react'
import { buildHeatField, paintHeatField, type HeatField } from '../../lib/heatField'
import { prefersReducedMotion } from '../../lib/media'
import type { Heatmap } from '../../types'

const EASE_MS = 180

/** Shows the risk surface under the routes, and eases it to the chosen hour. */
export function useHeatLayer(map: MapLibreMap | null, heatmap: Heatmap | null, hour: number) {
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
