import { Map as MapLibreMap, NavigationControl, setWorkerUrl } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useRef, useState } from 'react'
import type { Heatmap, TripPlan } from '../../types'
import { addRouteLayers, MAP_STYLE, PLAIN_STYLE, USA } from './mapStyle'
import { useCheckpoints } from './useCheckpoints'
import { useHeatLayer } from './useHeatLayer'
import { useMarkers } from './useMarkers'
import { useRouteLines } from './useRouteLines'

setWorkerUrl(workerUrl)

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
  const { map, problem } = useMap(container)

  useRouteLines(map, plan, selectedId, onSelect)
  useCheckpoints(map, plan, selectedId)
  useMarkers(map, plan, selectedId, onSelect)
  useHeatLayer(map, heatmap, hour)

  return (
    <>
      <div ref={container} className="map-canvas" />
      {problem === 'no-webgl' && (
        <p className="map-message">This browser cannot draw the map. All route details are still listed.</p>
      )}
      {problem === 'no-background' && (
        <p className="map-note" role="status">
          The background map could not be loaded.
        </p>
      )}
    </>
  )
}

/** Creates the map once. It is null until layers can be added. */
function useMap(container: React.RefObject<HTMLDivElement | null>) {
  const [map, setMap] = useState<MapLibreMap | null>(null)
  const [problem, setProblem] = useState<'no-webgl' | 'no-background' | null>(null)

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
      setProblem('no-webgl')
      return
    }
    instance.touchZoomRotate.disableRotation()
    instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')

    let usable = false
    let fellBack = false
    instance.on('style.load', () => {
      usable = true
      addRouteLayers(instance)
      setMap(instance)
    })
    instance.on('error', () => {
      // After the style has loaded, errors are single missing tiles and the map copes.
      if (usable || fellBack) return
      fellBack = true
      setProblem('no-background')
      instance.setStyle(PLAIN_STYLE)
    })
    return () => {
      setMap(null)
      instance.remove()
    }
  }, [container])

  return { map, problem }
}
