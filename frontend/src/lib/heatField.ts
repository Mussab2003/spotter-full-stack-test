/**
 * A smooth risk surface around the route corridor.
 *
 * MapLibre's built-in heatmap layer shows point *density*, so ten Low points close
 * together would look worse than one Severe point. This averages risk instead.
 * Which points affect which cell is worked out once; changing the hour only
 * recolours the cells, so the slider stays smooth.
 */
import type { HeatmapPoint, LonLat } from '../types'
import { RISK_LEVELS, RISK_STYLE } from './risk'

export const LAST_HOUR = 48
const MAX_CELLS_PER_SIDE = 220

export interface HeatField {
  width: number
  height: number
  /** Top-left, top-right, bottom-right, bottom-left, as MapLibre expects. */
  corners: [LonLat, LonLat, LonLat, LonLat]
  points: HeatmapPoint[]
  /** One entry per (cell, nearby point) pair; pairs of one cell are consecutive. */
  cellStart: Uint32Array
  pairPoint: Uint32Array
  pairWeight: Float32Array
}

// Web Mercator in units of the world's width, so the grid lines up with the map.
const toX = (lon: number) => lon / 360 + 0.5
const toY = (lat: number) => 0.5 - Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) / (2 * Math.PI)
const toLon = (x: number) => (x - 0.5) * 360
const toLat = (y: number) => (Math.atan(Math.exp((0.5 - y) * 2 * Math.PI)) * 360) / Math.PI - 90

export function buildHeatField(points: HeatmapPoint[]): HeatField | null {
  if (points.length === 0) return null
  const xs = points.map((p) => toX(p.lon))
  const ys = points.map((p) => toY(p.lat))
  const [minX, maxX] = [Math.min(...xs), Math.max(...xs)]
  const [minY, maxY] = [Math.min(...ys), Math.max(...ys)]

  // Wide enough to bridge the gaps between points, and visible on any trip length.
  const span = Math.hypot(maxX - minX, maxY - minY)
  const radius = Math.max(span * 0.07, medianGap(xs, ys) * 1.6, 1e-5)

  const left = minX - radius
  const top = minY - radius
  const spanX = maxX - minX + 2 * radius
  const spanY = maxY - minY + 2 * radius
  const cell = Math.max(spanX, spanY) / MAX_CELLS_PER_SIDE
  const width = Math.max(1, Math.round(spanX / cell))
  const height = Math.max(1, Math.round(spanY / cell))

  const cellStart = new Uint32Array(width * height + 1)
  const pairPoint: number[] = []
  const pairWeight: number[] = []
  for (let row = 0; row < height; row++) {
    const y = top + ((row + 0.5) / height) * spanY
    const rowPoints = ys.flatMap((py, i) => (Math.abs(py - y) < radius ? [i] : []))
    for (let col = 0; col < width; col++) {
      const x = left + ((col + 0.5) / width) * spanX
      for (const i of rowPoints) {
        const distance = Math.hypot(xs[i] - x, ys[i] - y) / radius
        if (distance < 1) {
          pairPoint.push(i)
          pairWeight.push((1 - distance * distance) ** 2)
        }
      }
      cellStart[row * width + col + 1] = pairPoint.length
    }
  }

  const [west, east] = [toLon(left), toLon(left + spanX)]
  const [north, south] = [toLat(top), toLat(top + spanY)]
  return {
    width,
    height,
    corners: [
      [west, north],
      [east, north],
      [east, south],
      [west, south],
    ],
    points,
    cellStart,
    pairPoint: Uint32Array.from(pairPoint),
    pairWeight: Float32Array.from(pairWeight),
  }
}

/** The typical distance from a point to its nearest neighbour. */
function medianGap(xs: number[], ys: number[]): number {
  const gaps = xs
    .map((x, i) => {
      let best = Infinity
      for (let j = 0; j < xs.length; j++) {
        const distance = Math.hypot(xs[j] - x, ys[j] - ys[i])
        if (distance > 0 && distance < best) best = distance
      }
      return best
    })
    .filter(Number.isFinite)
    .sort((a, b) => a - b)
  return gaps[Math.floor(gaps.length / 2)] ?? 0
}

/** Risk at a fractional hour. Null when either neighbouring hour has no forecast. */
export function riskAt(point: HeatmapPoint, hour: number): number | null {
  const before = Math.floor(hour)
  const from = point.risk[before] ?? null
  if (hour === before || from === null) return from
  const to = point.risk[before + 1] ?? null
  return to === null ? null : from + (to - from) * (hour - before)
}

const COLORS = RISK_LEVELS.map((level) => {
  const value = parseInt(RISK_STYLE[level].color.slice(1), 16)
  return [value >> 16, (value >> 8) & 255, value & 255]
})

/** Writes RGBA pixels for one hour into `pixels` (width * height * 4 bytes). */
export function paintHeatField(field: HeatField, hour: number, pixels: Uint8ClampedArray): void {
  const risks = field.points.map((point) => riskAt(point, hour))
  for (let cell = 0; cell < field.width * field.height; cell++) {
    let total = 0
    let sum = 0
    let nearest = 0
    for (let k = field.cellStart[cell]; k < field.cellStart[cell + 1]; k++) {
      const risk = risks[field.pairPoint[k]]
      if (risk === null) continue
      const weight = field.pairWeight[k]
      total += weight
      sum += weight * risk
      if (weight > nearest) nearest = weight
    }
    const p = cell * 4
    if (total === 0) {
      pixels[p + 3] = 0
      continue
    }
    const risk = sum / total
    const level = Math.min(Math.floor(risk), COLORS.length - 2)
    const t = risk - level
    for (let c = 0; c < 3; c++) {
      pixels[p + c] = COLORS[level][c] + (COLORS[level + 1][c] - COLORS[level][c]) * t
    }
    // Low risk stays faint; danger is stronger. Edges fade out.
    pixels[p + 3] = 255 * Math.min(1, nearest * 1.8) * (0.35 + 0.1 * risk)
  }
}
