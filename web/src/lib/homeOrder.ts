/**
 * The order of the cards on Today (plan.md M22, M38): the most important thing as the hero,
 * then every card with a problem or something live in full, then Your day beside the calm
 * cards as small tiles, then the news, what plays and the photo. NAS, Services, Backups,
 * Outside services and DNS blocking fold into the healthy line while they have nothing to report.
 */

export type HomeCardId =
  | 'briefing'
  | 'train'
  | 'nowPlaying'
  | 'today'
  | 'laundry'
  | 'apple'
  | 'photo'
  | 'countdown'
  | 'inbox'
  | 'running'
  | 'weather'
  | 'news'
  | 'air'
  | 'portfolio'
  | 'nas'
  | 'services'
  | 'backups'
  | 'outside'
  | 'dns'

/** The cards that live in the status strip while all is well. */
export type FoldedCardId = 'nas' | 'services' | 'backups' | 'outside' | 'dns'

/**
 * What a card has to say right now. `now` is an event happening (Today), the
 * only live state that is not enough for the hero on every card.
 */
export type CardState = 'hidden' | 'quiet' | 'live' | 'now' | 'warn' | 'down'

/** How many of the six columns of a wide screen a card takes; a phone gives each the full width. */
export type Span = 2 | 3 | 4 | 6

export interface PlacedCard {
  id: HomeCardId
  span: Span
}

export interface HomeOrder {
  hero: HomeCardId | null
  /** Problems and live cards, shown in full above the calm ones, best first. */
  lead: PlacedCard[]
  /** Whether Your day stands beside the tiles (else it is the hero). */
  day: boolean
  /** The calm cards as small tiles, always in the same place in the list. */
  tiles: HomeCardId[]
  /** The rows under the tiles. */
  rest: PlacedCard[]
  /** Folded cards with nothing to report: only in the healthy line. */
  folded: FoldedCardId[]
}

export const FOLDED: readonly FoldedCardId[] = ['nas', 'services', 'backups', 'outside', 'dns']

/** The calm cards that are tiles, in their fixed order: a figure is found where it was yesterday. */
const TILES: readonly HomeCardId[] = ['weather', 'air', 'running', 'portfolio', 'countdown', 'inbox']

/** Under the tiles: what plays, the news and the photo of the day. */
const REST: readonly HomeCardId[] = ['apple', 'news', 'photo']

/** Cards that only need a third of a wide screen. */
const NARROW: readonly HomeCardId[] = ['nowPlaying', 'laundry', 'outside', 'dns']

/** Live cards among themselves: the one with a deadline first. */
const LIVE_ORDER: readonly HomeCardId[] = ['train', 'briefing', 'nowPlaying', 'laundry']

const isFolded = (id: HomeCardId): id is FoldedCardId => (FOLDED as readonly string[]).includes(id)

/** Outside services can have a problem but never the hero: nothing the house can fix. */
const NEVER_HERO: HomeCardId[] = ['outside']

/**
 * The hero is the first of: something down, the train, a warning, music
 * playing, an event happening now.
 */
function pickHero(states: Partial<Record<HomeCardId, CardState>>): HomeCardId | null {
  const ids = (Object.keys(states) as HomeCardId[]).filter((id) => !NEVER_HERO.includes(id))
  const down = ids.find((id) => states[id] === 'down')
  if (down) return down
  if (states.train === 'live') return 'train'
  const warn = ids.find((id) => states[id] === 'warn')
  if (warn) return warn
  if (states.nowPlaying === 'live') return 'nowPlaying'
  if (states.today === 'now') return 'today'
  return null
}

/**
 * Cards in rows that are always full: a narrow card (a third) goes beside a wide one, equals
 * share a row, and one left over takes it whole.
 */
export function rows(ids: readonly HomeCardId[]): PlacedCard[] {
  const left = [...ids]
  const placed: PlacedCard[] = []
  const narrow = (id: HomeCardId) => NARROW.includes(id)
  while (left.length) {
    const first = left.shift()!
    const other = left.findIndex((id) => narrow(id) !== narrow(first))
    if (other >= 0) {
      const second = left.splice(other, 1)[0]
      placed.push({ id: first, span: narrow(first) ? 2 : 4 }, { id: second, span: narrow(second) ? 2 : 4 })
      continue
    }
    // Only cards of the same width are left: up to three narrow ones a row, or two wide ones.
    const row = [first, ...left.splice(0, narrow(first) ? 2 : 1)]
    placed.push(...row.map((id) => ({ id, span: (6 / row.length) as Span })))
  }
  return placed
}

/** What plays beside the news; with a photo, the news and the photo share a row. */
function restRows(ids: HomeCardId[]): PlacedCard[] {
  const [has, photo] = [ids.length > 1, ids.includes('photo')]
  return ids.map((id) => {
    if (id === 'apple') return { id, span: has && !photo ? 2 : 6 }
    return { id, span: photo ? 3 : has ? 4 : 6 }
  })
}

export function homeOrder(states: Partial<Record<HomeCardId, CardState>>): HomeOrder {
  const hero = pickHero(states)
  const shown = (Object.keys(states) as HomeCardId[]).filter((id) => {
    const state = states[id]
    if (!state || state === 'hidden' || id === hero) return false
    return !(isFolded(id) && state === 'quiet')
  })
  const rank = (id: HomeCardId) => (states[id] === 'down' ? 0 : states[id] === 'warn' ? 1 : 2 + LIVE_ORDER.indexOf(id))
  const lead = shown
    .filter((id) => id !== 'today' && !TILES.includes(id) && !REST.includes(id))
    .sort((a, b) => rank(a) - rank(b))

  return {
    hero,
    lead: rows(lead),
    day: shown.includes('today'),
    tiles: TILES.filter((id) => shown.includes(id)),
    rest: restRows(REST.filter((id) => shown.includes(id))),
    folded: FOLDED.filter((id) => states[id] === 'quiet' || states[id] === 'hidden'),
  }
}
