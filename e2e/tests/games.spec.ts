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

async function stub(page: Page) {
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

test('a game is added with its manual, and the list says so', async ({ page }) => {
  await stub(page)
  let sent: Record<string, unknown> = {}
  await page.route('**/api/games', async (r) => {
    if (r.request().method() !== 'POST') return r.fallback()
    sent = r.request().postDataJSON()
    await r.fulfill({ json: game('new-game', 'New game', 3, 5, 25, 'violet') })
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

  await expect(page).toHaveURL('/home/games')
  await expect(page.getByText('Added "New game".')).toBeVisible()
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
  await expect(page.getByLabel('Name')).toHaveValue('Risk Express')
  await page.getByRole('button', { name: 'Delete game' }).click()
  await page.getByRole('button', { name: 'Delete for good' }).click()
  await expect(page.getByText('Deleted "Risk Express".')).toBeVisible()
  expect(calls).toEqual(['GET', 'DELETE'])
})
