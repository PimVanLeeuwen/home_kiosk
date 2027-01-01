import type { Game, GameList } from '../lib/games'

/** Made-up games (Risk Express is real, its manual is not). */
export const game = (over: Partial<Game> = {}): Game => ({
  id: 'risk-express',
  name: 'Risk Express',
  min_players: 2,
  max_players: 6,
  minutes: 20,
  colour: 'orange',
  updated_at: '2027-01-01T12:00:00+00:00',
  manual: { version: 'abc123', size: 3_100_000, pages: [{ width: 700, height: 440 }, { width: 700, height: 440 }] },
  ...over,
})

const games = [
  game({ id: 'card-duel', name: 'Card duel', min_players: 2, max_players: 2, minutes: null, colour: 'pink' }),
  game(),
  game({ id: 'word-game', name: 'Wörd game', min_players: 4, max_players: 8, minutes: 90, colour: 'red', manual: null }),
]

export const GAMES: GameList = { as_of: '2027-01-01T12:00:00+00:00', stale: false, count: games.length, games }
