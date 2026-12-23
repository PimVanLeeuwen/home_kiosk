import { byDay, episodeCode, groupDownloads, upcomingDay } from './media'
import type { MediaDownload, MediaEpisode } from './types'

const NOW = new Date(2026, 9, 14, 10, 0) // a Wednesday
const ep = (series: string, day: number, hour: number): MediaEpisode => ({
  series, season: 1, episode: 2, title: '', air_date: new Date(2026, 9, day, hour).toISOString(), poster: null,
})

describe('media', () => {
  it('heads the week ahead with Today, Tomorrow, then the weekday', () => {
    expect(upcomingDay(new Date(2026, 9, 14, 21).toISOString(), NOW)).toBe('Today')
    expect(upcomingDay(new Date(2026, 9, 15, 3).toISOString(), NOW)).toBe('Tomorrow')
    expect(upcomingDay(new Date(2026, 9, 19, 21).toISOString(), NOW)).toBe('Monday')
  })

  it('groups episodes by day in their order', () => {
    const groups = byDay([ep('A', 14, 21), ep('B', 16, 3), ep('C', 16, 22)], NOW)

    expect(groups.map(([day, eps]) => [day, eps.map((e) => e.series)])).toEqual([
      ['Today', ['A']],
      ['Friday', ['B', 'C']],
    ])
  })

  it('writes episode codes', () => {
    expect(episodeCode({ season: 3, episode: 2 })).toBe('S3 E2')
  })
})

describe('groupDownloads', () => {
  const row = (id: number, detail: string, over: Partial<MediaDownload> = {}): MediaDownload => ({
    id: `sonarr:${id}`, kind: 'tv', title: 'Fieldwork', detail, size_bytes: 1000, left_bytes: 0, progress_pct: 100, time_left_seconds: null,
    client: 'Transmission', state: 'warning', message: 'Not imported', poster: null, ...over,
  })

  it('makes one of a season pack and counts its size once', () => {
    const [group, ...rest] = groupDownloads([row(1, 'S2 E1 · A'), row(2, 'S2 E2 · B')])
    expect(rest).toEqual([])
    expect(group).toMatchObject({ detail: 'S2 E1 to E2 · 2 episodes', size_bytes: 1000, progress_pct: 100 })
  })

  it('adds up separate files, and names no range with a gap in it', () => {
    const [group] = groupDownloads([row(1, 'S2 E1 · A', { size_bytes: 300 }), row(2, 'S2 E4 · D', { size_bytes: 100, left_bytes: 100, progress_pct: 0 })])
    expect(group).toMatchObject({ detail: 'S2 · 2 episodes', size_bytes: 400, progress_pct: 75 })
  })

  it('keeps other seasons, reasons, states and movies apart', () => {
    const list = [
      row(1, 'S2 E1 · A'), row(2, 'S3 E1 · A'), row(3, 'S2 E2 · B', { message: 'Sample' }), row(4, 'S2 E3 · C', { state: 'failed' }),
      row(5, 'Movie · 2025', { kind: 'movie' }), row(6, 'Movie · 2025', { kind: 'movie' }),
    ]
    expect(groupDownloads(list).map((g) => g.items.length)).toEqual([1, 1, 1, 1, 1, 1])
  })

  it('keeps episodes coming in on their own apart, but not a pack', () => {
    const coming = { state: 'downloading', message: null } as const
    expect(groupDownloads([row(1, 'S2 E1 · A', { ...coming, left_bytes: 500 }), row(2, 'S2 E2 · B', { ...coming, left_bytes: 200 })])).toHaveLength(2)
    expect(groupDownloads([row(1, 'S2 E1 · A', { ...coming, left_bytes: 500 }), row(2, 'S2 E2 · B', { ...coming, left_bytes: 500 })])).toHaveLength(1)
  })
})
