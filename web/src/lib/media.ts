import type { MediaDownload, MediaEpisode } from './types'

const weekday = new Intl.DateTimeFormat('en-GB', { weekday: 'long' })
const start = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()

/** "Today", "Tomorrow", then the weekday: headings for the week ahead. */
export function upcomingDay(iso: string, now: Date): string {
  const date = new Date(iso)
  const days = Math.round((start(date) - start(now)) / 86_400_000)
  if (days <= 0) return 'Today'
  if (days === 1) return 'Tomorrow'
  return weekday.format(date)
}

/** The week ahead split by day, keeping the order (soonest first). */
export function byDay(episodes: MediaEpisode[], now: Date): [string, MediaEpisode[]][] {
  const groups: [string, MediaEpisode[]][] = []
  for (const episode of episodes) {
    const label = episode.air_date ? upcomingDay(episode.air_date, now) : 'Unknown day'
    const last = groups.at(-1)
    if (last && last[0] === label) last[1].push(episode)
    else groups.push([label, [episode]])
  }
  return groups
}

/** "S3 E2". */
export const episodeCode = (e: Pick<MediaEpisode, 'season' | 'episode'>) => `S${e.season} E${e.episode}`

/** What the page shows as one download: a movie, an episode, or episodes of one season in the same state. */
export interface DownloadGroup {
  id: string
  /** The first of them, for what they share: title, poster, client, state and message. */
  item: MediaDownload
  items: MediaDownload[]
  detail: string
  size_bytes: number
  progress_pct: number
}

const EPISODE = /^S(\d+) E(\d+)/

/** "S2 E1 to E24 · 24 episodes", or "S2 · 3 episodes" when some in between are not among them. */
function groupDetail(items: MediaDownload[]): string {
  const [, season] = items[0].detail.match(EPISODE)!
  const numbers = items.map((d) => Number(d.detail.match(EPISODE)![2])).sort((a, b) => a - b)
  const first = numbers[0]
  const last = numbers[numbers.length - 1]
  const run = new Set(numbers).size === last - first + 1
  return `S${season}${run ? ` E${first} to E${last}` : ''} · ${items.length} episodes`
}

/**
 * Folds the queue's rows for one season that are in the same state for the same reason into one.
 * Sonarr has a row per episode, and gives every row of a season pack the whole pack's size: rows of
 * exactly the same size are one pack, counted once. Episodes that are still coming in on their own
 * stay apart, as each has its own progress.
 */
export function groupDownloads(downloads: MediaDownload[]): DownloadGroup[] {
  const groups = new Map<string, MediaDownload[]>()
  for (const d of downloads) {
    const season = d.kind === 'tv' ? d.detail.match(EPISODE)?.[1] : undefined
    const own = d.state === 'downloading' ? [d.size_bytes, d.left_bytes] : []
    const key = season ? JSON.stringify([d.title, d.poster, season, d.state, d.message, d.client, ...own]) : d.id
    groups.set(key, [...(groups.get(key) ?? []), d])
  }
  return [...groups.values()].map((items) => {
    const [item] = items
    if (items.length === 1) return { id: item.id, item, items, detail: item.detail, size_bytes: item.size_bytes, progress_pct: item.progress_pct }
    const pack = items.every((d) => d.size_bytes === item.size_bytes && d.left_bytes === item.left_bytes)
    const size = items.reduce((sum, d) => sum + d.size_bytes, 0)
    const left = items.reduce((sum, d) => sum + d.left_bytes, 0)
    return {
      id: item.id,
      item,
      items,
      detail: groupDetail(items),
      size_bytes: pack ? item.size_bytes : size,
      progress_pct: pack || size === 0 ? item.progress_pct : ((size - left) / size) * 100,
    }
  })
}
