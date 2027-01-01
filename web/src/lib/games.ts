import { fold } from './fuzzy'

/**
 * Games (plan.md M42): the household's games with their manuals, kept by the hub (app/games.py).
 * A game looks like the front of its printed case, in the same colour.
 */

export const GAME_COLOURS = {
  orange: '#f08a2c',
  red: '#f0684a',
  yellow: '#e3b94a',
  green: '#7fb56a',
  blue: '#a5c8d4',
  violet: '#b4aaff',
  pink: '#ec8fb6',
  white: '#d9dade',
} as const

export type GameColour = keyof typeof GAME_COLOURS

export interface GameManual {
  /** New with every upload, so an address with it can be kept for good. */
  version: string
  /** The PDF's bytes. */
  size: number
  /** Every page's size, in points. */
  pages: { width: number; height: number }[]
}

export interface Game {
  id: string
  name: string
  min_players: number
  max_players: number
  /** Playing time, when known. */
  minutes: number | null
  colour: GameColour
  updated_at: string
  manual: GameManual | null
}

/** `/api/games`, by name. */
export interface GameList {
  as_of: string
  stale: boolean
  count: number
  games: Game[]
}

const manualPath = (game: Pick<Game, 'id'>) => `/api/games/${encodeURIComponent(game.id)}`

/** The PDF itself. */
export const pdfUrl = (game: Pick<Game, 'id'>, manual: GameManual) => `${manualPath(game)}/manual.pdf?v=${manual.version}`

/** Page `n` (from 1) as a picture: one for the page's column, or a large one to zoom into. */
export const pageUrl = (game: Pick<Game, 'id'>, manual: GameManual, n: number, size: 'page' | 'zoom' = 'page') =>
  `${manualPath(game)}/pages/${n}/${size}?v=${manual.version}`

type Players = Pick<Game, 'min_players' | 'max_players'>

/** As on the case: "2-6", or "2" for a game for exactly two. */
export const playersText = ({ min_players: min, max_players: max }: Players) => (min === max ? `${min}` : `${min}-${max}`)

/** For screen readers: "2 to 6 players". */
export const playersLabel = ({ min_players: min, max_players: max }: Players) =>
  min === max ? `${min} ${min === 1 ? 'player' : 'players'}` : `${min} to ${max} players`

/** How many sit at the table: any number, exactly this many, or `SIX_UP` and more. */
export type PlayerFilter = number | null

export const SIX_UP = 6
export const PLAYER_FILTERS: readonly number[] = [2, 3, 4, 5, SIX_UP]

const fits = (game: Players, players: PlayerFilter) =>
  players === null || (game.max_players >= players && (players === SIX_UP || game.min_players <= players))

/** The games whose name has every word typed and that this many people can play. */
export function filterGames(games: Game[], query: string, players: PlayerFilter): Game[] {
  const words = fold(query).split(/\s+/).filter(Boolean)
  return games.filter((game) => fits(game, players) && words.every((word) => fold(game.name).includes(word)))
}
