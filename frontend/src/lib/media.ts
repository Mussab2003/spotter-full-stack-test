export const matchesMedia = (query: string): boolean => window.matchMedia(query).matches

export const prefersReducedMotion = (): boolean => matchesMedia('(prefers-reduced-motion: reduce)')
