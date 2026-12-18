import { expect, test } from '@playwright/test'
import { Shell } from './shell'

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const now = new Date()
const ago = (n: number) => iso(new Date(now.getFullYear(), now.getMonth(), now.getDate() - n))
// Made-up nights: twelve of the last fourteen, last night the best.
const nights = [13, 12, 11, 10, 8, 7, 6, 5, 4, 3, 1, 0].map((n, i) => ({
  day: ago(n), score: [71, 64, 80, 58, 75, 69, 82, 77, 49, 73, 66, 84][i], asleep_min: [410, 380, 450, 340, 430, 400, 470, 440, 250, 420, 390, 455][i],
  in_bed_min: 470, deep_pct: 21, light_pct: 54, rem_pct: 22, awake_pct: 3, awake_min: 12, naps_min: 0,
  bed_at: `${ago(n + 1)} 23:40`, woke_at: `${ago(n)} 07:15`, hrv_ms: 40 + (i % 5),
}))
const stage = (start: string, s: string, minutes: number) => ({ start, stage: s, minutes })
const SLEEP = {
  as_of: now.toISOString(), stale: false, connected: true,
  last: { ...nights.at(-1), bed_at: `${ago(1)} 23:20`, woke_at: `${ago(0)} 07:15`, last_night: true, stages: [
    stage('23:20', 'awake', 6), stage('23:26', 'light', 24), stage('23:50', 'deep', 62), stage('00:52', 'light', 38),
    stage('01:30', 'rem', 26), stage('01:56', 'light', 44), stage('02:40', 'deep', 41), stage('03:21', 'light', 52),
    stage('04:13', 'rem', 38), stage('04:51', 'awake', 3), stage('04:54', 'light', 61), stage('05:55', 'deep', 18),
    stage('06:13', 'rem', 44), stage('06:57', 'light', 18),
  ] },
  nights,
  average: { nights: 6, score: 69, asleep_min: 410, hrv_ms: 42 },
}

test('Sleep shows last night, its stages and the fortnight, from the Now tabs', async ({ page, isMobile }) => {
  await page.route('**/api/sleep', (r) => r.fulfill({ json: SLEEP }))
  await page.goto('/')

  await new Shell(page).open('Now', 'Sleep', isMobile)
  await expect(page).toHaveTitle('Sleep · Home hub')
  await expect(page.getByText('Last night in')).toBeVisible()
  const tiles = page.getByRole('region', { name: 'Last night' })
  await expect(tiles).toContainText('84')
  await expect(tiles).toContainText('7 h 35 min')
  await expect(page.getByRole('region', { name: 'Through the night' }).getByRole('img', { name: /Sleep stages through the night/ })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Two weeks' }).getByRole('listitem')).toHaveCount(14)
})

test('Sleep says how to connect COROS before there is a night', async ({ page }) => {
  await page.route('**/api/sleep', (r) => r.fulfill({ json: { ...SLEEP, connected: false, last: null, nights: [] } }))
  await page.goto('/now/sleep')

  await expect(page.getByText('COROS is not connected')).toBeVisible()
  await page.getByRole('link', { name: 'Settings, Running' }).click()
  await expect(page).toHaveURL(/\/settings\/running$/)
})
