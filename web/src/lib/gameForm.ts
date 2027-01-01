import { GAME_COLOURS, type Game, type GameColour } from './games'
import { MAX_BYTES, toBase64 } from './inbox'

/** The form to add or change a game (plan.md M42); app/games.py checks the same and more. */

export interface GameDraft {
  name: string
  /** The numbers as typed, so a field can be empty for a moment. */
  min: string
  max: string
  minutes: string
  colour: GameColour
}

export const MAX_MANUAL_MB = MAX_BYTES / (1024 * 1024)

export const draftOf = (game?: Game): GameDraft => ({
  name: game?.name ?? '',
  min: String(game?.min_players ?? 2),
  max: String(game?.max_players ?? 4),
  minutes: game?.minutes ? String(game.minutes) : '',
  colour: game?.colour ?? 'orange',
})

const whole = (text: string) => (/^\d+$/.test(text.trim()) ? Number(text) : NaN)
const between = (n: number, low: number, high: number) => n >= low && n <= high

/** What is wrong with the form, or undefined when it can be sent. */
export function draftProblem(draft: GameDraft, manual?: File): string | undefined {
  const [min, max] = [whole(draft.min), whole(draft.max)]
  if (!draft.name.trim()) return 'Give the game a name.'
  if (!between(min, 1, 99) || !between(max, 1, 99)) return 'Players are whole numbers from 1 to 99.'
  if (max < min) return 'The most players cannot be fewer than the least.'
  if (draft.minutes.trim() && !between(whole(draft.minutes), 1, 999)) return 'The playing time is in whole minutes, at most 999.'
  return manual && manualProblem(manual)
}

/** Why this file cannot be the manual, before it is sent; the hub reads the file itself. */
export function manualProblem(file: File): string | undefined {
  if (file.type !== 'application/pdf' && !/\.pdf$/i.test(file.name)) return 'The manual has to be a PDF.'
  if (file.size === 0) return 'This PDF is empty.'
  if (file.size > MAX_BYTES) return `At most ${MAX_MANUAL_MB} MB for a manual.`
  return undefined
}

/** The case front while the form is filled in: what does not fit yet shows as little as it can. */
export function preview(draft: GameDraft, hasManual: boolean) {
  const min = whole(draft.min) || 1
  return {
    name: draft.name.trim() || 'Name',
    min_players: min,
    max_players: Math.max(min, whole(draft.max) || 1),
    minutes: whole(draft.minutes) || null,
    colour: draft.colour,
    hasManual,
  }
}

/** What the hub gets; without a new PDF the manual it has stays. */
export async function submission(draft: GameDraft, manual?: File) {
  return {
    name: draft.name.trim(),
    min_players: whole(draft.min),
    max_players: whole(draft.max),
    minutes: draft.minutes.trim() ? whole(draft.minutes) : null,
    colour: draft.colour,
    ...(manual ? { manual: await toBase64(manual) } : {}),
  }
}

export const COLOUR_NAMES = Object.keys(GAME_COLOURS) as GameColour[]
