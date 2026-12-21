import { Popup, type GeoJSONSource, type Map as MapLibreMap, type MapLayerMouseEvent } from 'maplibre-gl'
import { useEffect } from 'react'
import { formatDateTime, formatReading } from '../../lib/format'
import { controlsCoverMap } from '../../lib/media'
import { RISK_STYLE } from '../../lib/risk'
import type { Checkpoint, TripPlan } from '../../types'

const NO_PADDING = { top: 0, bottom: 0, left: 0, right: 0 }

/** Draws the selected route's checkpoints and shows their weather on hover or tap. */
export function useCheckpoints(map: MapLibreMap | null, plan: TripPlan | null, selectedId: string | null) {
  useEffect(() => {
    if (!map) return
    const route = plan?.routes.find((r) => r.id === selectedId)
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
      // Opens on the side where no control would hide it.
      popup.setPadding(controlsCoverMap() ? { top: 70, bottom: 160, left: 10, right: 10 } : NO_PADDING)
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
  // One of the backup weather services has no gusts.
  const gusts = c.gust_mph === null ? '' : ` (gusts ${formatReading(c.gust_mph, 0, 'mph')})`
  for (const text of [
    formatDateTime(c.eta),
    `Wind ${formatReading(c.wind_mph, 1, 'mph')}${gusts}`,
    `Rain ${formatReading(c.rain_in_hr, 2, 'in/h')} · Snow ${formatReading(c.snow_in_hr, 2, 'in/h')}`,
  ]) {
    const line = document.createElement('div')
    line.textContent = text
    box.append(line)
  }
  return box
}
