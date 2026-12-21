import { useEffect, useState } from 'react'
import { fetchPlaces } from '../api/client'

const MIN_LENGTH = 3
const PAUSE_MS = 250 // one request per pause in typing, not per key

/** Suggestions for the text, while `wanted`. The last ones stay until new ones replace them. */
export function usePlaceSuggestions(text: string, wanted: boolean): string[] {
  const [found, setFound] = useState<{ query: string; places: string[] }>({ query: '', places: [] })
  const query = text.trim().toLowerCase()
  const active = wanted && query.length >= MIN_LENGTH

  useEffect(() => {
    if (!active) return
    const controller = new AbortController()
    const show = (places: string[]) => {
      if (!controller.signal.aborted) setFound({ query, places })
    }
    const timer = setTimeout(() => {
      fetchPlaces(query, controller.signal).then(show, () => show([]))
    }, PAUSE_MS)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query, active])

  // Those for "dal" still suit "dall", but not "denver".
  return active && found.query !== '' && query.startsWith(found.query) ? found.places : []
}
