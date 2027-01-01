import { expect, test, type Page } from '@playwright/test'
import { Shell } from './shell'

// Made-up games and figures, besides Risk Express.
const game = (id: string, name: string, min: number, max: number, minutes: number, colour: string, manual = true) => ({
  id, name, min_players: min, max_players: max, minutes, colour, updated_at: '2027-01-01T12:00:00+00:00',
  manual: manual ? { version: 'v1', size: 3_100_000, pages: [{ width: 700, height: 440 }, { width: 700, height: 440 }] } : null,
})
const GAMES = [
  game('card-duel', 'Card duel', 2, 2, 15, 'pink'),
  game('dice-game', 'Dice game', 2, 5, 30, 'blue'),
  game('mini-cards', 'Mini cards', 2, 4, 10, 'green'),
  game('risk-express', 'Risk Express', 2, 6, 20, 'orange'),
  game('tile-game', 'Tile game', 2, 4, 45, 'yellow'),
  game('word-game', 'Word game', 4, 8, 30, 'red', false),
]

const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64')

async function stub(page: Page) {
  await page.route('**/api/games/*/pages/**', (r) => r.fulfill({ body: PNG, contentType: 'image/png' }))
  await page.route('**/api/games/*', (r) => {
    const found = GAMES.find((g) => r.request().url().endsWith(`/${g.id}`))
    return found ? r.fulfill({ json: { as_of: '', stale: false, game: found } }) : r.fulfill({ status: 404, json: { detail: 'No such game.' } })
  })
  await page.route('**/api/games', (r) =>
    r.fulfill({ json: { as_of: '2027-01-01T12:00:00+00:00', stale: false, count: GAMES.length, games: GAMES } }))
}

test('Games opens from the Home space, and finds a game for who is at the table', async ({ page, isMobile }) => {
  await stub(page)
  await page.goto('/')
  await new Shell(page).open('Home', 'Games', isMobile)

  await expect(page).toHaveURL('/home/games')
  await expect(page).toHaveTitle('Games · Home hub')
  const games = page.getByRole('list', { name: 'Games' }).getByRole('listitem')
  await expect(games).toHaveCount(6)
  await expect(games.filter({ hasText: 'Risk Express' })).toContainText('2 to 6 players')
  await expect(games.filter({ hasText: 'Word game' })).toContainText('no manual yet')

  await page.getByRole('group', { name: 'Players' }).getByRole('button', { name: '6+' }).click()
  await expect(games).toHaveText([/Risk Express/, /Word game/])
  await page.getByRole('searchbox', { name: 'Search games' }).fill('risk')
  await expect(games).toHaveText([/Risk Express/])
  // Nothing sticks out sideways on a phone.
  expect(await page.getByRole('main').evaluate((m) => m.scrollWidth <= m.clientWidth)).toBe(true)
})

test('a game is added with its manual, and opens', async ({ page }) => {
  await stub(page)
  let sent: Record<string, unknown> = {}
  await page.route('**/api/games', async (r) => {
    if (r.request().method() !== 'POST') return r.fallback()
    sent = r.request().postDataJSON()
    await r.fulfill({ json: GAMES[3] })
  })

  await page.goto('/home/games')
  await page.getByRole('link', { name: 'Add a game' }).click()
  await page.getByLabel('Name').fill('New game')
  await page.getByLabel('Players from').fill('3')
  await page.getByLabel('Players to').fill('5')
  await page.getByLabel('Minutes').fill('25')
  // A tap lands on the swatch: the radio itself is there for the keyboard and screen readers.
  const violet = page.getByRole('radio', { name: 'violet' })
  await violet.locator('xpath=..').click()
  await expect(violet).toBeChecked()
  await page.getByLabel('Manual').setInputFiles({ name: 'rules.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.7 made up') })
  await expect(page.getByText('rules.pdf')).toBeVisible()
  await page.getByRole('button', { name: 'Save' }).click()

  await expect(page).toHaveURL('/home/games/risk-express')
  await expect(page.getByText('Added "Risk Express".')).toBeVisible()
  expect(sent).toMatchObject({ name: 'New game', min_players: 3, max_players: 5, minutes: 25, colour: 'violet' })
  expect(Buffer.from(String(sent.manual), 'base64').toString()).toBe('%PDF-1.7 made up')
})

test('a game is changed, and deleted after a second tap', async ({ page }) => {
  await stub(page)
  const calls: string[] = []
  await page.route('**/api/games/risk-express', (r) => {
    calls.push(r.request().method())
    const risk = GAMES.find((g) => g.id === 'risk-express')
    return r.fulfill({ json: r.request().method() === 'GET' ? { as_of: '', stale: false, game: risk } : risk })
  })
  await page.goto('/home/games')
  await page.getByRole('link', { name: /Risk Express/ }).click()
  await page.getByRole('link', { name: 'Edit' }).click()
  await expect(page.getByLabel('Name')).toHaveValue('Risk Express')
  await page.getByRole('button', { name: 'Delete game' }).click()
  await page.getByRole('button', { name: 'Delete for good' }).click()
  await expect(page.getByText('Deleted "Risk Express".')).toBeVisible()
  expect(calls).toEqual(['GET', 'GET', 'DELETE'])
})

test('a game opens its manual; a page zooms full screen and Back closes it', async ({ page, isMobile }) => {
  await stub(page)
  await page.goto('/home/games')
  await page.getByRole('link', { name: /Risk Express/ }).click()
  await expect(new Shell(page).heading()).toHaveText('Risk Express')
  await expect(page.getByRole('link', { name: 'Open PDF' })).toHaveAttribute('href', '/api/games/risk-express/manual.pdf?v=v1')
  const thumbs = page.getByRole('navigation', { name: 'Pages', exact: true })
  await expect(thumbs).toBeVisible({ visible: !isMobile })
  if (!isMobile) {
    // The last page cannot scroll to the top, and is still the one marked; scrolling marks it too.
    const marked = thumbs.locator('[aria-current]')
    await expect(marked).toHaveAccessibleName('Go to page 1')
    await thumbs.getByRole('button', { name: 'Go to page 2' }).click()
    await expect(marked).toHaveAccessibleName('Go to page 2')
    await page.getByRole('main').evaluate((m) => m.scrollTo(0, 0))
    await expect(marked).toHaveAccessibleName('Go to page 1')
    await page.getByRole('main').evaluate((m) => m.scrollTo(0, m.scrollHeight))
    await expect(marked).toHaveAccessibleName('Go to page 2')
  }

  await page.getByRole('button', { name: 'Zoom in on page 1' }).click()
  const dialog = page.getByRole('dialog', { name: 'Page 1 of 2' })
  const view = dialog.getByRole('region', { name: 'The page, zoomed in' })
  const width = () => dialog.getByRole('img').evaluate((i) => i.getBoundingClientRect().width)
  await expect(dialog.getByRole('img')).toBeVisible()
  // It opens filling the screen, so the wide sheet runs off a phone's sides.
  if (isMobile) expect(await view.evaluate((v) => v.scrollWidth > v.clientWidth * 2)).toBe(true)
  const before = await width()
  await dialog.getByRole('button', { name: 'Zoom in' }).click()
  expect(await width()).toBeCloseTo(before * 1.5, 0)

  await dialog.getByRole('button', { name: 'Next page' }).click()
  await expect(page.getByRole('dialog', { name: 'Page 2 of 2' })).toBeVisible()
  await page.goBack()
  await expect(page.getByRole('dialog', { name: /^Page/ })).toHaveCount(0)
  await expect(page).toHaveURL('/home/games/risk-express')

  await page.getByRole('button', { name: 'Zoom in on page 2' }).click()
  await expect(page.getByRole('dialog', { name: 'Page 2 of 2' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog', { name: /^Page/ })).toHaveCount(0)
  await expect(page).toHaveURL('/home/games/risk-express')
})
