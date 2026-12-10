import { useState } from 'react'
import { episodeCode } from '../../lib/media'
import { seasonName, seasonPath, type LibraryEpisode, type LibrarySeries, type Replacement } from '../../lib/mediaLibrary'
import { useApi } from '../../lib/useApi'
import { inputClass } from '../ui/fieldStyles'
import { ReplaceConfirm } from './ReplaceConfirm'

interface Props {
  series: LibrarySeries[]
  replacing: Set<number>
  onReplaced: (made: Replacement) => void
}

function Episodes({ seriesId, season, replacing, onReplaced }: { seriesId: number; season: number } & Omit<Props, 'series'>) {
  const { data, error } = useApi<{ episodes: LibraryEpisode[] }>(seasonPath(seriesId, season))
  const [chosen, setChosen] = useState<number>()

  if (error) return <p className="mt-2 text-small text-down">{error.message}</p>
  if (!data) return <p className="mt-2 text-small text-muted">Asking Sonarr…</p>
  if (!data.episodes.length) return <p className="mt-2 text-small text-muted">No episodes with a file in this season.</p>
  return (
    <>
      <label className="mt-2 block">
        <span className="sr-only">Episode</span>
        <select className={inputClass} value={chosen ?? ''} onChange={(e) => setChosen(e.target.value ? Number(e.target.value) : undefined)}>
          <option value="">Episode…</option>
          {data.episodes.map((e) => (
            <option key={e.id} value={e.id} disabled={replacing.has(e.id)}>
              {`${episodeCode(e)}${e.title ? ` · ${e.title}` : ''}${replacing.has(e.id) ? ' (replacing)' : ''}`}
            </option>
          ))}
        </select>
      </label>
      {chosen != null && (
        <ReplaceConfirm
          key={chosen}
          episodeId={chosen}
          onCancel={() => setChosen(undefined)}
          onDone={(made) => {
            setChosen(undefined)
            onReplaced(made)
          }}
        />
      )}
    </>
  )
}

/** An older episode: series, then season, then an episode with a file (plan.md M41). */
export function EpisodePicker({ series, replacing, onReplaced }: Props) {
  const [seriesId, setSeriesId] = useState<number>()
  const [season, setSeason] = useState<number>()
  const picked = series.find((s) => s.id === seriesId)

  return (
    <section aria-label="An older episode" className="mt-3 border-t border-glass-line pt-3">
      <h3 className="text-label eyebrow text-faint">An older episode</h3>
      <div className="mt-2 grid gap-2 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <label className="block">
          <span className="sr-only">Series</span>
          <select
            className={inputClass}
            value={seriesId ?? ''}
            onChange={(e) => {
              const id = e.target.value ? Number(e.target.value) : undefined
              setSeriesId(id)
              const first = series.find((s) => s.id === id)?.seasons
              setSeason(first?.length === 1 ? first[0] : undefined)
            }}
          >
            <option value="">Series…</option>
            {series.map((s) => (
              <option key={s.id} value={s.id}>
                {s.year ? `${s.title} (${s.year})` : s.title}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="sr-only">Season</span>
          <select
            className={inputClass}
            value={season ?? ''}
            disabled={!picked}
            onChange={(e) => setSeason(e.target.value === '' ? undefined : Number(e.target.value))}
          >
            <option value="">Season…</option>
            {picked?.seasons.map((n) => (
              <option key={n} value={n}>
                {seasonName(n)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {picked && season != null && (
        <Episodes key={`${picked.id}-${season}`} seriesId={picked.id} season={season} replacing={replacing} onReplaced={onReplaced} />
      )}
    </section>
  )
}
