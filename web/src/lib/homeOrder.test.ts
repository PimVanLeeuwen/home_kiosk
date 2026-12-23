import { homeOrder, rows, type CardState, type HomeCardId } from './homeOrder'

const calm = {
  today: 'quiet',
  weather: 'quiet',
  news: 'quiet',
  air: 'quiet',
  portfolio: 'quiet',
  apple: 'hidden',
  nas: 'quiet',
  services: 'quiet',
  backups: 'quiet',
  outside: 'quiet',
} as const

const at = (over: Partial<Record<HomeCardId, CardState>> = {}) => homeOrder({ ...calm, ...over })
const lead = (order: ReturnType<typeof homeOrder>) => order.lead.map((c) => c.id)

describe('homeOrder', () => {
  it('folds the quiet house cards into the healthy line and puts the calm cards beside your day', () => {
    expect(at()).toEqual({
      hero: null,
      lead: [],
      day: true,
      tiles: ['weather', 'air', 'portfolio'],
      rest: [{ id: 'news', span: 6 }],
      folded: ['nas', 'services', 'backups', 'outside'],
    })
  })

  it('keeps the tiles in one order, whatever else shows', () => {
    const tiles = ['weather', 'air', 'running', 'portfolio', 'countdown', 'inbox']
    expect(at({ inbox: 'quiet', countdown: 'quiet', running: 'quiet' }).tiles).toEqual(tiles)
    expect(at({ inbox: 'quiet', countdown: 'quiet', running: 'live', train: 'live' }).tiles).toEqual(tiles)
  })

  it('makes the train the hero and puts live cards in full above your day', () => {
    const order = at({ train: 'live', today: 'live', laundry: 'live', briefing: 'live' })
    expect(order.hero).toBe('train')
    expect(order.lead).toEqual([{ id: 'briefing', span: 4 }, { id: 'laundry', span: 2 }])
    expect(order.day).toBe(true)
  })

  it('lets something down beat the train, and unfolds it out of the healthy line', () => {
    const order = at({ train: 'live', backups: 'down', nas: 'warn' })
    expect(order.hero).toBe('backups')
    expect(order.folded).toEqual(['services', 'outside'])
    expect(lead(order)).toEqual(['nas', 'train'])
  })

  it('puts the music in the hero, and an outside incident first in full but never as the hero', () => {
    expect(at({ nowPlaying: 'live' }).hero).toBe('nowPlaying')
    const order = at({ outside: 'warn', laundry: 'live' })
    expect(order.hero).toBeNull()
    expect(lead(order)).toEqual(['outside', 'laundry'])
  })

  it('gives the tiles the full width when an event under way makes your day the hero', () => {
    const order = at({ today: 'now' })
    expect([order.hero, order.day]).toEqual(['today', false])
  })

  it('never makes the morning digest the hero', () => {
    const order = at({ briefing: 'live' })
    expect(order.hero).toBeNull()
    expect(order.lead).toEqual([{ id: 'briefing', span: 6 }])
  })

  it('fills the row under the tiles with the news, what plays and the photo', () => {
    expect(at({ apple: 'live' }).rest).toEqual([{ id: 'apple', span: 2 }, { id: 'news', span: 4 }])
    expect(at({ photo: 'quiet' }).rest).toEqual([{ id: 'news', span: 3 }, { id: 'photo', span: 3 }])
    expect(at({ photo: 'quiet', apple: 'quiet' }).rest).toEqual([{ id: 'apple', span: 6 }, { id: 'news', span: 3 }, { id: 'photo', span: 3 }])
  })
})

describe('rows', () => {
  it.each<[HomeCardId[], number[]]>([
    [['nas'], [6]],
    [['laundry'], [6]],
    [['nas', 'services'], [3, 3]],
    [['outside', 'laundry'], [3, 3]],
    [['outside', 'laundry', 'dns'], [2, 2, 2]],
    [['nas', 'services', 'laundry'], [4, 2, 6]],
    [['laundry', 'nas'], [2, 4]],
  ])('fills every row for %j', (ids, spans) => {
    expect(rows(ids).map((c) => c.span)).toEqual(spans)
  })
})
