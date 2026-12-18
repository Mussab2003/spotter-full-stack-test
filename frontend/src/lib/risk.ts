import type { Risk } from '../types'

/** Display order and colours only. The server decides the level. */
export const RISK_LEVELS: readonly Risk[] = ['low', 'moderate', 'high', 'severe', 'no_travel']

interface RiskStyle {
  label: string
  /** Solid colour for dots, bars and the heatmap. */
  color: string
  chipBackground: string
  chipText: string
}

export const RISK_STYLE: Record<Risk, RiskStyle> = {
  low: { label: 'Low', color: '#2E9E6B', chipBackground: '#E3F4EB', chipText: '#14553A' },
  moderate: { label: 'Moderate', color: '#E8B923', chipBackground: '#FBF2CC', chipText: '#5F4A00' },
  high: { label: 'High', color: '#EE7B2A', chipBackground: '#FDE6D3', chipText: '#7F3706' },
  severe: { label: 'Severe', color: '#D13B30', chipBackground: '#FADBD8', chipText: '#8E1D15' },
  no_travel: { label: 'No travel', color: '#2B2140', chipBackground: '#2B2140', chipText: '#FFFFFF' },
  unknown: { label: 'Unknown', color: '#98A2B3', chipBackground: '#EEF1F5', chipText: '#3B4656' },
}

/** Explains which load rule applies to this weight. */
export function loadRuleHint(pounds: number): string {
  if (pounds > 40_000) {
    return 'Over 40,000 lb: winds of 35–44 mph count as Severe and 45+ mph is No Travel.'
  }
  if (pounds > 30_000) return 'Over 30,000 lb: winds of 45–54 mph count as No Travel.'
  return 'At this weight, wind only stops travel at 55 mph or more.'
}
