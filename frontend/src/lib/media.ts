const matchesMedia = (query: string): boolean => window.matchMedia(query).matches

/** True where the form is beside the map, whose controls then lie over it. The width matches the CSS. */
export const isWideLayout = (): boolean => matchesMedia('(min-width: 1121px)')

export const prefersReducedMotion = (): boolean => matchesMedia('(prefers-reduced-motion: reduce)')
