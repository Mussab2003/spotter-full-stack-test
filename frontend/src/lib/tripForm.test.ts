import { expect, it } from 'vitest'
import { defaultFields, isSameTrip, toRequest, validate } from './tripForm'

const trip = toRequest(defaultFields())

it('accepts the default trip', () => {
  expect(validate(trip)).toEqual({})
})

it('reports every missing field at once', () => {
  const empty = toRequest({ ...defaultFields(), origin: ' ', destination: '', departure: '', load_lb: '' })
  expect(Object.keys(validate(empty))).toEqual(['origin', 'destination', 'departure', 'load_lb'])
})

it('rejects the same place twice, however it is typed', () => {
  expect(validate({ ...trip, origin: 'Dallas, TX', destination: 'dallas, tx' }).destination).toMatch(
    'different',
  )
})

it('ignores outer spaces when deciding whether the trip changed', () => {
  expect(isSameTrip(trip, toRequest({ ...defaultFields(), origin: ' Dallas, TX ' }))).toBe(true)
  expect(isSameTrip(trip, { ...trip, checkpoint_miles: 10 })).toBe(false)
})
