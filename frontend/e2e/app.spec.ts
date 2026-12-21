import { AxeBuilder } from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { openApp, plan, search } from './fixtures'

const SCREENS = [
  { name: 'small phone', width: 320, height: 640 },
  { name: 'phone', width: 390, height: 844 },
  { name: 'phone on its side', width: 844, height: 390 },
  { name: 'large phone', width: 600, height: 960 },
  { name: 'tablet', width: 768, height: 1024 },
  { name: 'tablet on its side', width: 1024, height: 768 },
  { name: 'narrow laptop', width: 1121, height: 800 },
  { name: 'laptop', width: 1280, height: 800 },
]

for (const { name, width, height } of SCREENS) {
  test(`fits a ${name} and has no accessibility problems`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    await openApp(page)
    await search(page)

    const sideways = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    expect(sideways).toBeLessThanOrEqual(0)

    // The risk column is the point of the table, so it must be visible without scrolling sideways.
    const table = (await page.locator('.table-scroll').boundingBox())!
    const chip = (await page.locator('.checkpoints .risk-chip').first().boundingBox())!
    expect(chip.x + chip.width).toBeLessThanOrEqual(table.x + table.width)

    const { violations } = await new AxeBuilder({ page }).analyze()
    expect(violations.map((v) => `${v.id}: ${v.nodes[0].target}`)).toEqual([])
  })
}

test('selecting on the map, in the cards and by slider all work together', async ({ page }) => {
  await openApp(page)
  await search(page)
  await expect(page.getByText('The background map could not be loaded.')).toBeVisible()

  await page.getByRole('button', { name: /^C · .*Via I-40/ }).click()
  await expect(page.getByRole('heading', { name: 'Checkpoints · Route C Via I-40' })).toBeVisible()
  await page.locator('.route-card', { hasText: 'Via I-35' }).click()
  await expect(page.locator('.route-tag', { hasText: 'B ·' })).toHaveAttribute('aria-pressed', 'true')

  const slider = page.getByRole('slider')
  const map = page.locator('.map-stage')
  let before = await map.screenshot()
  await expect // wait until the map has stopped moving
    .poll(async () => {
      const last = before
      before = await map.screenshot()
      return before.equals(last)
    })
    .toBe(true)
  await slider.fill('30')
  await expect(slider).toHaveAttribute('aria-valuetext', /30 hours after departure/)
  await expect.poll(async () => (await map.screenshot()).equals(before)).toBe(false)
})

test('suggestions fit a small phone and have no accessibility problems', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 })
  await openApp(page)
  await page.getByLabel('Destination').fill('aus')
  const list = page.getByRole('listbox')
  await expect(list).toBeVisible()
  await page.keyboard.press('ArrowDown')
  const box = (await list.boundingBox())!
  expect(box.x).toBeGreaterThanOrEqual(0)
  expect(box.x + box.width).toBeLessThanOrEqual(320)
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${v.id}: ${v.nodes[0].target}`)).toEqual([])
  await page.keyboard.press('Enter')
  await expect(page.getByLabel('Destination')).toHaveValue('Austin, Texas')
})

test('keeps the trip in view when the screen is turned', async ({ page }) => {
  await page.setViewportSize({ width: 844, height: 390 })
  await openApp(page)
  await search(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await expect
    .poll(async () => {
      const map = (await page.locator('.map-stage').boundingBox())!
      const ends = await page.locator('.endpoint').all()
      const boxes = await Promise.all(ends.map(async (end) => (await end.boundingBox())!))
      return boxes.map((b) => b.x >= map.x && b.x + b.width <= map.x + map.width)
    })
    .toEqual([true, true])
})

test('brings the results into view on a phone', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 600 })
  await openApp(page)
  await search(page)
  await expect(page.getByRole('heading', { name: '3 route options' })).toBeInViewport()
})

test('keeps the map in view after a search on a small laptop', async ({ page }) => {
  await page.setViewportSize({ width: 1150, height: 700 })
  await openApp(page)
  await search(page)
  await expect(page.getByRole('slider')).toBeInViewport()
  expect(await page.evaluate(() => window.scrollY)).toBe(0)
})

test('a full trip works from the keyboard', async ({ page }) => {
  await openApp(page)
  await page.getByLabel('Origin', { exact: true }).focus()
  await page.keyboard.press('Enter')
  const card = page.locator('.route-card', { hasText: 'Via I-40' })
  await card.focus()
  await page.keyboard.press('Space')
  await expect(card).toHaveAttribute('aria-pressed', 'true')
  await page.getByRole('slider').focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByText('+1 h')).toBeVisible()
})

test('stays quick with a coast-to-coast trip at 10 miles', async ({ page }) => {
  await openApp(page, { plan: plan(281) })
  await search(page)
  const took = await page.evaluate(async () => {
    const cards = document.querySelectorAll<HTMLElement>('.route-card')
    const start = performance.now()
    cards[1].click()
    await new Promise((done) => requestAnimationFrame(() => setTimeout(done)))
    return performance.now() - start
  })
  console.log(`switching to a route with 281 checkpoints: ${took.toFixed(0)} ms`)
  expect(took).toBeLessThan(1000) // generous, for slow CI machines
})
