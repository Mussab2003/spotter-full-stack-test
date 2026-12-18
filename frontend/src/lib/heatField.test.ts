import { describe, expect, it } from 'vitest'
import { buildHeatField, paintHeatField, riskAt } from './heatField'

const point = (lat: number, lon: number, ...risk: (number | null)[]) => ({ lat, lon, risk })

/** The colour painted at the centre of the field. */
function centreColor(points: ReturnType<typeof point>[], hour: number) {
  const field = buildHeatField(points)!
  const pixels = new Uint8ClampedArray(field.width * field.height * 4)
  paintHeatField(field, hour, pixels)
  const cell = Math.floor(field.height / 2) * field.width + Math.floor(field.width / 2)
  return [...pixels.slice(cell * 4, cell * 4 + 4)]
}

describe('riskAt', () => {
  it('blends between hours and keeps gaps unknown', () => {
    const p = point(0, 0, 0, 4, null)
    expect(riskAt(p, 0.5)).toBe(2)
    expect(riskAt(p, 1)).toBe(4)
    expect(riskAt(p, 1.5)).toBeNull()
    expect(riskAt(p, 48)).toBeNull()
  })
})

describe('heat field', () => {
  it('returns nothing without points', () => {
    expect(buildHeatField([])).toBeNull()
  })
  it('does not turn many low points into a high one', () => {
    const crowd = Array.from({ length: 20 }, () => point(35, -100, 0))
    expect(centreColor(crowd, 0).slice(0, 3)).toEqual([46, 158, 107])
  })
  it('paints nothing where the forecast is missing', () => {
    expect(centreColor([point(35, -100, null)], 0)[3]).toBe(0)
  })
  it('paints no-travel in the no-travel colour', () => {
    expect(centreColor([point(35, -100, 4)], 0).slice(0, 3)).toEqual([43, 33, 64])
  })
})
