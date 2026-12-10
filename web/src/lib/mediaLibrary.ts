/** Replacing a wrong episode (plan.md M41): the library, the confirm step and the progress. */

/** One episode Sonarr imported lately, while that import is still its file. */
export interface RecentEpisode {
  episode_id: number
  series_id: number
  series: string
  season: number
  episode: number
  title: string
  /** What was downloaded, as Sonarr names the import. */
  release: string
  imported_at: string | null
  poster: string | null
}

export interface LibrarySeries {
  id: number
  title: string
  year: number | null
  /** Seasons with at least one file, specials (0) last. */
  seasons: number[]
  poster: string | null
}

/** `/api/media/library`: Recently added and the series for the picker. */
export interface LibraryView {
  as_of: string
  stale: boolean
  recent: RecentEpisode[]
  series: LibrarySeries[]
}

export interface LibraryEpisode {
  id: number
  season: number
  episode: number
  title: string
  air_date: string | null
}

/** `/api/media/episodes/{id}`: what Replace would do, for the confirm step. */
export interface ReplaceCandidate {
  episode_id: number
  series_id: number
  series: string
  season: number
  episode: number
  title: string
  release: string
  file_id: number
  /** The grab to blocklist; null when Sonarr's history has none. */
  grab_id: number | null
  /** A replacement of it is still open. */
  replacing: boolean
}

export type ReplacementState = 'searching' | 'downloading' | 'imported' | 'nothing_found'

export interface Replacement {
  id: number
  episode_id: number
  series_id: number
  series: string
  season: number
  episode: number
  title: string
  /** The wrong one. */
  release: string
  blocklisted: boolean
  state: ReplacementState
  progress_pct: number | null
  /** What Sonarr is downloading or imported instead. */
  new_release: string | null
  started_at: string
  updated_at: string
  poster: string | null
}

export interface ReplacementsView {
  as_of: string
  stale: boolean
  replacements: Replacement[]
}

export const seasonPath = (seriesId: number, season: number) => `/api/media/library/series/${seriesId}/seasons/${season}`
export const candidatePath = (episodeId: number) => `/api/media/episodes/${episodeId}`
export const replacePath = (episodeId: number) => `/api/media/episodes/${episodeId}/replace`

/** "Season 2", or "Specials" for season 0. */
export const seasonName = (season: number) => (season === 0 ? 'Specials' : `Season ${season}`)

/** Where a replacement stands, in a few words. */
export function replacementText(r: Pick<Replacement, 'state' | 'progress_pct'>): string {
  switch (r.state) {
    case 'searching':
      return 'Looking for another'
    case 'downloading':
      return r.progress_pct ? `Downloading, ${Math.round(r.progress_pct)}%` : 'Found one, waiting to download'
    case 'imported':
      return 'Replaced'
    case 'nothing_found':
      return 'Nothing found yet'
  }
}

/** A replacement Sonarr is still working on. */
export const isOpen = (r: Pick<Replacement, 'state'>) => r.state === 'searching' || r.state === 'downloading'
