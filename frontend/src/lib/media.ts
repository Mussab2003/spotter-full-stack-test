const matchesMedia = (query: string): boolean => window.matchMedia(query).matches

/** True where the legend and the slider lie over the map. The width matches map.css. */
export const controlsCoverMap = (): boolean => matchesMedia('(min-width: 1121px)')

export const prefersReducedMotion = (): boolean => matchesMedia('(prefers-reduced-motion: reduce)')
