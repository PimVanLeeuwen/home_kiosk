import { expect, test } from '@playwright/test'
import { Shell } from './shell'

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const now = new Date()
const today = iso(now)
// A made-up loop in the North Sea.
const route = Array.from({ length: 50 }, (_, i) => {
  const t = (i / 49) * Math.PI * 2
  return [52.5 + 0.01 * Math.sin(t), 3.5 + 0.016 * Math.cos(t), i ? 300 + 30 * Math.sin(i / 4) : null]
})
const session = {
  uid: 's1', date: today, time: '18:00', name: 'Threshold Intervals', kind: 'Intervals', distance_m: 8300, estimate: '45m - 50m',
  estimate_s: 2850, race: false, steps: ['2km warm up'],
  blocks: [{ kind: 'easy', metres: 2000, seconds: null, pace: null }, { kind: 'work', metres: 800, seconds: null, pace: 255 }],
}
const OVERVIEW = {
  as_of: now.toISOString(), stale: false, has_plan: true,
  last: { id: 'r1', start: new Date(Date.now() - 50 * 3600e3).toISOString(), name: 'Outdoor Run', indoor: false, duration_s: 3248,
    distance_m: 10400, pace_s_per_km: 312, elevation_up_m: 12, avg_hr: 148, max_hr: 171, energy_kcal: 690, temperature_c: 9,
    bests: { '5k': 1421, '10k': 3002, half: null }, route, splits: [], heart: [], session: 'Long Run' },
  week: Array.from({ length: 7 }, (_, i) => {
    const monday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - ((now.getDay() + 6) % 7))
    return { date: iso(new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + i)), planned_m: 5000, sessions: ['Easy Run'], done_m: 0, routes: [] }
  }),
  totals: { week_m: 0, week_planned_m: 35000, last4_m: 120000, prev4_m: 110000, streak_weeks: 4, runs_this_year: 90, year_m: 900000 },
  bests: { '5k': { seconds: 1421, start: '2026-09-12T07:00:00Z', id: 'a' }, '10k': null, half: null, longest: null },
  next: session, today: { ran: false, session }, race: null,
}

test('Running shows the last run and the next session, and Home has the card on a session day', async ({ page, isMobile }) => {
  await page.route('**/api/runs/overview', (r) => r.fulfill({ json: OVERVIEW }))
  await page.goto('/')

  const card = page.getByRole('region', { name: 'Today: Threshold Intervals' })
  await expect(card).toContainText('8,3 km · 45m - 50m · 18:00')
  if (isMobile) {
    await card.getByRole('link', { name: /Running/ }).click()
  } else {
    await new Shell(page).tabs('Now').getByRole('link', { name: 'Running' }).click()
  }
  await expect(page).toHaveTitle('Running · Home hub')
  await expect(page.getByRole('region', { name: /Last run/ })).toContainText('10,4')
  await expect(page.getByRole('region', { name: 'Next: today, Threshold Intervals' })).toBeVisible()
  await expect(page.getByText('Run today')).toBeVisible()
})

test("a COROS run shows its watch, its form and its laps against Runna's steps", async ({ page, isMobile }) => {
  const lap = (over: object) => ({ start_s: 0, seconds: 192, metres: 800, avg_hr: 168, max_hr: 175, cadence_spm: 182, power_w: 310,
    intensity: 'active', pace_s_per_km: 250, stride_m: 1.32, step: 'work', target_s_per_km: 255, ...over })
  const laps = [lap({ seconds: 720, metres: 2000, pace_s_per_km: 360, step: 'easy', target_s_per_km: null }), lap({ start_s: 720 })]
  await page.route('**/api/runs/overview', (r) => r.fulfill({ json: { ...OVERVIEW, last: { ...OVERVIEW.last, source: 'coros',
    device: 'COROS PACE 4 Pro', cadence_spm: 176, power_w: 268, stride_m: 1.09, laps, laps_matched: true, session: 'Threshold Intervals' } } }))
  await page.goto('/now/running')

  const last = page.getByRole('region', { name: /Last run/ })
  await expect(last).toContainText('COROS PACE 4 Pro')
  await expect(last.getByLabel('Form')).toContainText('268 W')
  const card = page.getByRole('region', { name: 'Laps' })
  await expect(card).toContainText("against Runna's Threshold Intervals")
  await expect(card.getByRole('row', { name: /Rep 1/ })).toContainText('4:104:15−5')
  // On the phone the form columns give way; the pace and its target stay.
  await expect(card.getByRole('columnheader', { name: 'Power' })).toBeVisible({ visible: !isMobile })
})

test('the load, COROS fitness and the fitness trend show on Running, and the load on the Home card', async ({ page }) => {
  const load = { ratio: 1.12, word: 'building', week: 320, weekly: 286, runs: 11, without_hr: 0, resting_hr: 48, max_hr: 189,
    chart: { fitness: Array.from({ length: 42 }, (_, i) => 20 + i / 4), fatigue: Array.from({ length: 42 }, (_, i) => 18 + i / 2), day: Array(42).fill(0) } }
  const fitness = { vo2max: 52.4, vo2max_change: 1.5, race: { name: 'half', seconds: 6450, change_s: -130 } }
  const trend = { since: '2026-06-22', vo2max: [['2026-11-02', 49.6], ['2026-11-30', 51.2], ['2026-12-14', 52.4]], threshold: [['2026-12-14', 268]],
    easy: { bpm: 140, weeks: [['2026-07-06', 348, 2], ['2026-10-05', 340, 1], ['2026-12-14', 331, 2]] } }
  await page.route('**/api/runs/overview', (r) => r.fulfill({ json: { ...OVERVIEW, load, fitness, trend } }))
  await page.goto('/')
  await expect(page.getByRole('region', { name: 'Today: Threshold Intervals' })).toContainText('Load this week 1,12, building')

  await page.goto('/now/running')
  const tiles = page.getByRole('region', { name: 'Load and fitness' })
  await expect(tiles.getByRole('region', { name: 'Load' })).toContainText('1,12')
  await expect(tiles.getByRole('region', { name: 'VO2max' })).toContainText('+1,5 in 6 wk')
  await expect(tiles.getByRole('region', { name: 'Half predicted' })).toContainText('−2:10 in 6 wk')
  await expect(page.getByRole('img', { name: /Fitness and fatigue over six weeks/ })).toBeVisible()
  const fit = page.getByRole('region', { name: 'Fitness', exact: true })
  await expect(fit.getByRole('img', { name: /Easy pace at 140 bpm by week, 5:48 to 5:31/ })).toBeVisible()
  await expect(fit).toContainText('Threshold pace 4:28 /km')
})

test("Home's streets are fetched in Settings and show under the year, with the runs elsewhere counted", async ({ page }) => {
  let fetched: string | null = null
  const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64')
  const area = { runs: 88, last: '2026-10-25T07:00:00+00:00', counts: {} }
  await page.route('**/api/runs/streets', (r) => {
    if (r.request().method() === 'POST') fetched = new Date().toISOString()
    const counts = fetched ? { major: 4, minor: 30, path: 10, water: 1, park: 2 } : {}
    return r.fulfill({
      json: {
        areas: [
          { ...area, key: '52.500,3.500', home: true, where: 'home', fetched_at: fetched, counts },
          { ...area, key: '53.300,3.500', home: false, runs: 2, where: 'about 90 km north', fetched_at: null },
        ],
      },
    })
  })
  await page.route('**/api/runs/streets/picture*', (r) => r.fulfill({ body: PNG, contentType: 'image/png' }))
  await page.route('**/api/runs/r1/streets*', (r) => r.fulfill({ body: PNG, contentType: 'image/png' }))
  await page.route('**/api/runs/overview', (r) =>
    r.fulfill({ json: { ...OVERVIEW, last: { ...OVERVIEW.last, streets_at: fetched }, streets_at: fetched, runs_elsewhere: 2 } }),
  )

  await page.goto('/settings/running')
  await expect(page.getByText('Elsewhere, about 90 km north')).toBeVisible()
  await page.getByRole('button', { name: 'Fetch the streets: home' }).click()
  await expect(page.getByText(/44 streets and paths, 1 waters, 2 parks/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Fetch the streets: about 90 km north' })).toBeVisible()

  await page.goto('/now/running')
  const card = page.getByRole('region', { name: /Your streets/ })
  await expect(card).toContainText('90 runs · 900 km · 2 runs elsewhere')
  await expect(card.getByRole('img')).toBeVisible()
  // The last run over its area's streets.
  await expect(page.getByRole('img', { name: /The route of the last run, .* km, over its streets/ })).toBeVisible()
  await expect(page.getByRole('region', { name: /Last run/ }).locator('image')).toHaveAttribute('href', /\/api\/runs\/r1\/streets\?v=/)
})

test("COROS connects in Settings through COROS's login, then shows when it last looked", async ({ page, baseURL }) => {
  const off = { state: 'off', connected_at: null, last_poll: null, last_run: null, runs_kept: 0, error: null }
  const connected = { ...off, state: 'connected', connected_at: new Date().toISOString(), last_poll: new Date(Date.now() - 5 * 60e3).toISOString(),
    last_run: null, runs_kept: 0 }
  let state: object = off
  await page.route('**/api/coros', (r) => r.fulfill({ json: state }))
  await page.route('**/api/coros/connect', (r) => r.fulfill({ json: { url: 'https://mcpeu.coros.com/oauth2/authorize?client_id=hub-1&state=s' } }))
  // COROS's login: the owner signs in and COROS sends the browser back through the hub's callback.
  await page.route('https://mcpeu.coros.com/**', (r) => {
    state = connected
    return r.fulfill({ status: 302, headers: { location: `${baseURL}/settings/running?coros=connected` } })
  })
  await page.route('**/api/coros/check', (r) => r.fulfill({ json: { kept: 1, files: 1, status: { ...connected, last_poll: new Date().toISOString(), last_run: new Date().toISOString(), runs_kept: 1 } } }))
  await page.route('**/api/runs/streets', (r) => r.fulfill({ json: { areas: [] } }))

  await page.goto('/settings/running')
  await page.getByRole('button', { name: 'Connect COROS' }).click()

  await expect(page.getByRole('heading', { name: 'COROS is connected' })).toBeVisible()
  await expect(page.getByRole('status')).toHaveText('COROS is connected.')
  await expect(page.getByText(/Looked 5 min ago/)).toBeVisible()
  await page.getByRole('button', { name: 'Look for new runs' }).click()
  await expect(page.getByRole('status')).toHaveText('1 new run kept.')
})
