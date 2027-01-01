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
