import { GAMES, game } from '../test/gameFixtures'
import { filterGames, playersLabel, playersText } from './games'

const names = (query: string, players: number | null) => filterGames(GAMES.games, query, players).map((g) => g.name)

describe('games', () => {
  it('writes the players as on the case, and in words', () => {
    expect([playersText(game()), playersLabel(game())]).toEqual(['2-6', '2 to 6 players'])
    const duel = game({ max_players: 2 })
    expect([playersText(duel), playersLabel(duel)]).toEqual(['2', '2 players'])
    expect(playersLabel(game({ min_players: 1, max_players: 1 }))).toBe('1 player')
  })

  it('finds the games this many people can play, six meaning six or more', () => {
    expect(names('', null)).toHaveLength(3)
    expect(names('', 2)).toEqual(['Card duel', 'Risk Express'])
    expect(names('', 3)).toEqual(['Risk Express'])
    expect(names('', 4)).toEqual(['Risk Express', 'Wörd game'])
    expect(names('', 6)).toEqual(['Risk Express', 'Wörd game'])
    expect(filterGames([game({ min_players: 7, max_players: 9 })], '', 6)).toHaveLength(1)
  })

  it('searches names by every word, whatever the accents and capitals', () => {
    expect(names('express RISK', null)).toEqual(['Risk Express'])
    expect(names('word', null)).toEqual(['Wörd game'])
    expect(names('word', 2)).toEqual([])
  })
})
