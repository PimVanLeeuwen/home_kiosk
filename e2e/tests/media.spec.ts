import { expect, test } from '@playwright/test'
import { Shell } from './shell'

const MEDIA = {
  as_of: new Date().toISOString(), stale: false, errors: {},
  downloads: [
    { id: 'sonarr:1', kind: 'tv', title: 'Harbour Lights', detail: 'S2 E5 · The Breakwater', size_bytes: 1.4e9, left_bytes: 3.9e8, progress_pct: 72, time_left_seconds: 372, client: 'SABnzbd', state: 'downloading', message: null, poster: null },
    { id: 'sonarr:2', kind: 'tv', title: 'Northbound', detail: 'S3 E2 · Cold Front', size_bytes: 2.1e9, left_bytes: 1.2e9, progress_pct: 41, time_left_seconds: null, client: 'Transmission', state: 'warning', message: 'The download is stalled with no connections', poster: null },
  ],
  missing: [{ series: 'The Long Coast', season: 1, episode: 5, title: 'Low Water', air_date: new Date(Date.now() - 2 * 86_400_000).toISOString(), poster: null }],
  missing_total: 1,
  upcoming: [],
}

test('Media shows downloads, what needs a look, and missing episodes', async ({ page }) => {
  await page.route('**/api/media', (route) => route.fulfill({ json: MEDIA }))
  await page.goto('/house/media')
  const shell = new Shell(page)

  await expect(shell.heading()).toHaveText('Media')
  await expect(page.getByText('1 needs a look')).toBeVisible()
  const downloads = page.getByRole('region', { name: 'Downloading', exact: true })
  await expect(downloads.getByRole('progressbar', { name: /Harbour Lights/ })).toHaveAttribute('aria-valuenow', '72')
  await expect(downloads).toContainText('The download is stalled with no connections')
  await expect(page.getByRole('region', { name: 'Missing', exact: true })).toContainText('aired 2 days ago')
  await expect(page.getByRole('region', { name: 'Next to air' })).toContainText('Nothing airs in the coming week.')
})

test('Media folds a stuck season pack into one download with its episodes behind it', async ({ page }) => {
  const stuck = [1, 2, 3].map((n) => ({
    id: `sonarr:9${n}`, kind: 'tv', title: 'Fieldwork', detail: `S2 E${n} · Part ${n}`, size_bytes: 4e10, left_bytes: 0, progress_pct: 100,
    time_left_seconds: null, client: 'Transmission', state: 'warning', message: 'Not every episode was imported', poster: null,
  }))
  await page.route('**/api/media', (route) => route.fulfill({ json: { ...MEDIA, downloads: stuck } }))
  await page.goto('/house/media')

  await expect(page.getByText('1 needs a look')).toBeVisible()
  const downloads = page.getByRole('region', { name: 'Downloading', exact: true })
  await expect(downloads.getByText('Not every episode was imported')).toHaveCount(1)
  await expect(downloads.getByText('S2 E3 · Part 3')).toBeHidden()
  await downloads.getByText('Episodes', { exact: true }).click()
  await expect(downloads.getByText('S2 E3 · Part 3')).toBeVisible()
})

test('Media is reachable from the navigation', async ({ page, isMobile }) => {
  await page.route('**/api/media', (route) => route.fulfill({ json: MEDIA }))
  const shell = new Shell(page)
  await page.goto('/')

  await shell.open('House', 'Media', isMobile)
  await expect(page).toHaveURL('/house/media')
})

const OVERVIEW = {
  as_of: new Date().toISOString(), stale: false, errors: {}, idle_viewers: 0, genres: ['Drama'],
  viewers: [{ name: 'pim', plays: 49, watch_seconds: 105_334 }],
  library: { movies: 127, shows: 27, episodes: 1564, size_bytes: 4.7e12, added_movies: 0, added_episodes: 8 },
  requests: { pending: 1, processing: 13, available: 0, completed: 58 },
  latest_requests: [{ title: 'VisionQuest', year: '2026', kind: 'tv', by: 'pim', state: 'failed', poster: null }],
}

test('Media adds requests, who watched and the library', async ({ page }) => {
  await page.route('**/api/media', (route) => route.fulfill({ json: MEDIA }))
  await page.route('**/api/media/overview', (route) => route.fulfill({ json: OVERVIEW }))
  await page.goto('/house/media')

  const requests = page.getByRole('region', { name: 'Requests' })
  await expect(requests).toContainText('waiting for approval')
  await expect(requests).toContainText('VisionQuest')
  await expect(requests).toContainText('Failed')
  await expect(page.getByRole('region', { name: 'Watching · 30 days' })).toContainText('29,3 h')
  await expect(page.getByRole('region', { name: 'Library' })).toContainText('1.564')
})

const WRONG = 'Harbour.Lights.S02E05.1080p.WEB.h264-WRONG'
const LIBRARY = {
  as_of: new Date().toISOString(), stale: false,
  recent: [
    { episode_id: 301, series_id: 12, series: 'Harbour Lights', season: 2, episode: 5, title: 'The Breakwater', release: WRONG, imported_at: new Date(Date.now() - 3_600_000).toISOString(), poster: null },
    { episode_id: 302, series_id: 30, series: 'Northbound', season: 3, episode: 1, title: 'Thaw', release: 'Northbound.S03E01', imported_at: new Date(Date.now() - 7_200_000).toISOString(), poster: null },
  ],
  series: [{ id: 30, title: 'Northbound', year: 2025, seasons: [3], poster: null }],
}

test('Media replaces a wrong episode after asking first', async ({ page }) => {
  let replacements: object[] = []
  let replaced = 0
  await page.route('**/api/media', (route) => route.fulfill({ json: MEDIA }))
  await page.route('**/api/media/library', (route) => route.fulfill({ json: LIBRARY }))
  await page.route('**/api/media/replacements', (route) =>
    route.fulfill({ json: { as_of: new Date().toISOString(), stale: false, replacements } }))
  await page.route('**/api/media/episodes/301', (route) =>
    route.fulfill({ json: { episode_id: 301, series_id: 12, series: 'Harbour Lights', season: 2, episode: 5, title: 'The Breakwater', release: WRONG, file_id: 9001, grab_id: 49, replacing: false } }))
  await page.route('**/api/media/episodes/301/replace', (route) => {
    replaced += 1
    replacements = [{ id: 1, episode_id: 301, series_id: 12, series: 'Harbour Lights', season: 2, episode: 5, title: 'The Breakwater', release: WRONG, blocklisted: true, state: 'searching', progress_pct: null, new_release: null, started_at: new Date().toISOString(), updated_at: new Date().toISOString(), poster: null }]
    return route.fulfill({ json: replacements[0] })
  })
  await page.goto('/house/media')

  const recent = page.getByRole('region', { name: 'Recently added' })
  await recent.getByRole('button', { name: 'Wrong episode: Harbour Lights S2 E5' }).click()
  const ask = recent.getByRole('group', { name: 'Replace Harbour Lights S2 E5' })
  await expect(ask).toContainText(WRONG)
  await expect(ask).toContainText('Sonarr blocklists this release')
  expect(replaced).toBe(0)

  await ask.getByRole('button', { name: 'Replace' }).click()
  await expect(page.getByRole('region', { name: 'Replacing' })).toContainText('Looking for another')
  await expect(recent.getByText('Replacing')).toBeVisible()
  expect(replaced).toBe(1)
})

test('Media finds an older episode to replace', async ({ page }) => {
  await page.route('**/api/media', (route) => route.fulfill({ json: MEDIA }))
  await page.route('**/api/media/library', (route) => route.fulfill({ json: LIBRARY }))
  await page.route('**/api/media/library/series/30/seasons/3', (route) =>
    route.fulfill({ json: { as_of: new Date().toISOString(), stale: false, episodes: [{ id: 411, season: 3, episode: 2, title: 'Cold Front', air_date: null }] } }))
  await page.route('**/api/media/episodes/411', (route) =>
    route.fulfill({ json: { episode_id: 411, series_id: 30, series: 'Northbound', season: 3, episode: 2, title: 'Cold Front', release: 'Northbound.S03E02', file_id: 7, grab_id: null, replacing: false } }))
  await page.goto('/house/media')

  const older = page.getByRole('region', { name: 'An older episode' })
  await older.getByRole('combobox', { name: 'Series' }).selectOption('30')
  await older.getByRole('combobox', { name: 'Episode' }).selectOption('411')
  const ask = older.getByRole('group', { name: 'Replace Northbound S3 E2' })
  await expect(ask).toContainText('cannot be blocklisted')
  await expect(ask.getByRole('button', { name: 'Replace' })).toBeEnabled()
})
