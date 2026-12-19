import { act, render, renderHook, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it, vi } from 'vitest'
import { ApiError, fetchHeatmap, planTrip } from './api/client'
import { sampleHeatmap, samplePlan } from './api/sample'
import App from './App'
import { useTripPlan } from './hooks/useTripPlan'
import type { TripRequest } from './types'

// jsdom has no WebGL, so the map itself is checked in the browser instead.
vi.mock('./components/map/RouteMap', () => ({ RouteMap: () => <div data-testid="map" /> }))

vi.mock('./api/client', async (original) => ({
  ...(await original<typeof import('./api/client')>()),
  planTrip: vi.fn(),
  fetchHeatmap: vi.fn(),
}))

const request: TripRequest = {
  origin: 'Dallas, TX',
  destination: 'Denver, CO',
  departure: '2026-12-20T06:00',
  load_lb: 38000,
  checkpoint_miles: 50,
}
const plan = samplePlan(request)

const search = () => userEvent.click(screen.getByRole('button', { name: 'Find safest route' }))

beforeEach(() => {
  vi.mocked(planTrip).mockReset().mockResolvedValue(plan)
  vi.mocked(fetchHeatmap).mockReset().mockResolvedValue(sampleHeatmap(request))
})

it('shows the recommendation, all routes and the checkpoints of the selected one', async () => {
  render(<App />)
  await search()
  expect(await screen.findByText('Route A · Via Amarillo')).toBeInTheDocument()
  expect(vi.mocked(planTrip).mock.calls[0][0]).toMatchObject({ load_lb: 38000, checkpoint_miles: 50 })

  const wichita = screen.getByRole('button', { name: /Via Wichita.*No-travel zone/ })
  await userEvent.click(wichita)
  expect(wichita).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('heading', { name: 'Checkpoints · Route B Via Wichita' })).toBeInTheDocument()
  const rows = within(screen.getByRole('table')).getAllByRole('row')
  expect(rows).toHaveLength(plan.routes[2].checkpoints.length + 1)
  expect(await screen.findByRole('slider')).toHaveAttribute('max', '48')
})

it('blocks an invalid trip before calling the server', async () => {
  render(<App />)
  await userEvent.clear(screen.getByLabelText('Load weight'))
  await search()
  expect(screen.getByRole('alert')).toHaveTextContent('above 0 lb')
  expect(screen.getByLabelText('Load weight')).toHaveFocus()
  expect(planTrip).not.toHaveBeenCalled()
})

it('shows a server field error beside its input', async () => {
  vi.mocked(planTrip).mockRejectedValue(
    new ApiError('Place not found.', { field: 'origin', retryable: false }),
  )
  render(<App />)
  await search()
  expect(await screen.findByText('Place not found.')).toBeInTheDocument()
  expect(screen.getByLabelText('Origin')).toBeInvalid()
  expect(screen.getByLabelText('Origin')).toHaveFocus()
})

it('lets the user retry after a server failure', async () => {
  vi.mocked(planTrip).mockRejectedValueOnce(new ApiError('The weather service is busy.'))
  render(<App />)
  await search()
  expect(await screen.findByText('The weather service is busy.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('Route A · Via Amarillo')).toBeInTheDocument()
})

it('offers no retry when the trip itself cannot work', async () => {
  vi.mocked(planTrip).mockRejectedValue(new ApiError('No drivable route.', { retryable: false }))
  render(<App />)
  await search()
  expect(await screen.findByText('No drivable route.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
})

it('says do not travel when even the best route is blocked', async () => {
  vi.mocked(planTrip).mockResolvedValue({ ...plan, routes: [plan.routes[2]], recommended_route_id: 'B' })
  render(<App />)
  await search()
  expect(await screen.findByText('Do not travel · least risky option')).toBeInTheDocument()
  expect(screen.queryByText('Recommended')).not.toBeInTheDocument()
})

it('warns when the results no longer match the form', async () => {
  render(<App />)
  await search()
  await screen.findByText('Route A · Via Amarillo')
  await userEvent.click(screen.getByRole('radio', { name: '10 mi' }))
  expect(screen.getByText(/Trip details changed/)).toBeInTheDocument()
})

it('shows each warning once, including those only the heatmap has', async () => {
  vi.mocked(planTrip).mockResolvedValue({ ...plan, warnings: ['Backup weather.'] })
  vi.mocked(fetchHeatmap).mockResolvedValue({
    ...sampleHeatmap(request),
    warnings: ['Backup weather.', 'Some forecasts are missing.'],
  })
  render(<App />)
  await search()
  expect(await screen.findByText('Some forecasts are missing.')).toBeInTheDocument()
  expect(screen.getAllByText('Backup weather.')).toHaveLength(1)
})

it('ignores the answer to a search that a newer one replaced', async () => {
  let answerFirst: (answer: typeof plan) => void = () => {}
  vi.mocked(planTrip).mockImplementationOnce(() => new Promise((resolve) => (answerFirst = resolve)))
  const { result } = renderHook(() => useTripPlan())
  act(() => void result.current.submit(request))
  const firstSignal = vi.mocked(planTrip).mock.calls[0][1]
  await act(() => result.current.submit({ ...request, origin: 'Austin, TX' }))
  expect(firstSignal.aborted).toBe(true)
  await act(async () => answerFirst({ ...plan, reason: 'Old answer.' }))
  expect(result.current.plan).toEqual({ status: 'ready', data: plan })
})

it('keeps the routes when only the heatmap fails, and can retry it', async () => {
  vi.mocked(fetchHeatmap).mockRejectedValueOnce(new ApiError('Busy.'))
  render(<App />)
  await search()
  expect(await screen.findByText(/heatmap could not be loaded/)).toBeInTheDocument()
  expect(screen.getByText('Route A · Via Amarillo')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByRole('slider')).toBeInTheDocument()
  expect(planTrip).toHaveBeenCalledTimes(1)
})
