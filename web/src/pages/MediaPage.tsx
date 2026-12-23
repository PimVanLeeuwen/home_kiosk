import type { ReactNode } from 'react'
import { Card } from '../components/ui/Card'
import { Loading, StaleNote, Unavailable } from '../components/ui/states'
import { DownloadTile } from '../components/media/DownloadTile'
import { RecentCard } from '../components/media/RecentCard'
import { ReplacingCard } from '../components/media/ReplacingCard'
import { RequestsCard } from '../components/media/RequestsCard'
import { LibraryCard, WatchingCard } from '../components/media/WatchingCard'
import { Poster } from '../components/media/Poster'
import { PageHeader } from '../components/PageHeader'
import { StatTile, StatTiles } from '../components/ui/StatTile'
import { GlowDot } from '../components/ui/GlowDot'
import { Pill } from '../components/ui/Pill'
import { formatAgo, formatTime } from '../lib/format'
import { byDay, episodeCode, groupDownloads } from '../lib/media'
import { isOpen, type LibraryView, type ReplacementsView } from '../lib/mediaLibrary'
import type { Media, MediaEpisode, MediaOverview } from '../lib/types'
import { useApi } from '../lib/useApi'

const NAMES: Record<string, string> = { sonarr: 'Sonarr', radarr: 'Radarr' }

function Empty({ children }: { children: ReactNode }) {
  return (
    <p className="flex items-center gap-2.5 py-1.5 text-muted">
      <GlowDot tone="up" />
      {children}
    </p>
  )
}

function EpisodeRow({ episode, right }: { episode: MediaEpisode; right: ReactNode }) {
  return (
    <li className="grid grid-cols-[34px_minmax(0,1fr)_auto] items-center gap-3 border-glass-line py-2 not-first:border-t">
      <Poster poster={episode.poster} title={episode.series} small />
      <div className="min-w-0">
        <p className="truncate text-small font-medium">
          {episode.series} <span className="font-normal text-muted">{episodeCode(episode)}</span>
        </p>
        {episode.title && <p className="truncate text-small text-muted">{episode.title}</p>}
      </div>
      <span className="text-right text-small whitespace-nowrap text-faint">{right}</span>
    </li>
  )
}

export function MediaPage() {
  const { data, error } = useApi<Media>('/api/media', 60_000)
  // Tracearr and Seerr; left out entirely when not set up (no Tracearr key).
  const { data: overview } = useApi<MediaOverview>('/api/media/overview', 300_000)
  // Recently added and replacing a wrong episode (plan.md M41); left out without Sonarr.
  const library = useApi<LibraryView>('/api/media/library', 300_000)
  const replacements = useApi<ReplacementsView>('/api/media/replacements', 15_000)
  const replacing = new Set(replacements.data?.replacements.filter(isOpen).map((r) => r.episode_id))
  const replaced = () => {
    replacements.reload()
    library.reload()
  }
  const now = new Date()
  const downloads = groupDownloads(data?.downloads ?? [])
  const needLook = downloads.filter(({ item }) => item.state === 'failed' || item.state === 'warning').length

  return (
    <>
      <PageHeader
        title="Media"
        subtitle="What is downloading, missing and airing next"
        status={
          data &&
          (needLook ? (
            <Pill tone="warn">
              {needLook} need{needLook === 1 ? 's' : ''} a look
            </Pill>
          ) : downloads.length ? (
            <Pill tone="accent">{downloads.length} downloading</Pill>
          ) : (
            <Pill tone="up">All quiet</Pill>
          ))
        }
      />

      {!data && (error ? <Unavailable what="Media" /> : <Loading />)}

      {data && (
        <>
          {Object.entries(data.errors).map(([source, reason]) => (
            <p key={source} role="status" className="-mt-3 mb-4 text-small text-warn">
              {NAMES[source] ?? source} could not be read ({reason}); its part is missing below.
            </p>
          ))}

          <StatTiles label="Summary" count={3}>
            <StatTile title="Downloads" figure={downloads.length} sub="in the queue" />
            <StatTile
              title="Episodes missing"
              figure={data.missing_total}
              sub="across the series"

              tone={data.missing_total > 0 ? 'warn' : undefined}
            />
            <StatTile title="Airing this week" figure={data.upcoming.length} sub="new episodes" />
          </StatTiles>

          <div className="grid items-start gap-3.5 md:gap-5 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
            <div className="grid gap-3.5 md:gap-5">
              {!!replacements.data?.replacements.length && <ReplacingCard replacements={replacements.data.replacements} />}
              <Card title="Downloading" note="Sonarr · Radarr">
                {downloads.length ? (
                  <ul className="space-y-2.5">
                    {downloads.map((group) => (
                      <DownloadTile key={group.id} group={group} />
                    ))}
                  </ul>
                ) : (
                  <Empty>Nothing downloading</Empty>
                )}
              </Card>
              {overview && <RequestsCard overview={overview} />}
              {library.data && <RecentCard library={library.data} replacing={replacing} onReplaced={replaced} />}
            </div>

            <div className="grid gap-3.5 md:gap-5">
              <Card
                title="Missing"
                actions={data.missing_total > 0 && <Pill tone="warn">{data.missing_total} {data.missing_total === 1 ? 'episode' : 'episodes'}</Pill>}
              >
                {data.missing.length ? (
                  <ul>
                    {data.missing.map((e) => (
                      <EpisodeRow key={`${e.series}-${e.season}-${e.episode}`} episode={e} right={e.air_date ? `aired ${formatAgo(e.air_date, now)}` : ''} />
                    ))}
                  </ul>
                ) : (
                  <Empty>Nothing missing</Empty>
                )}
                {data.missing_total > data.missing.length && (
                  <p className="mt-2 text-small text-faint">The newest {data.missing.length} of {data.missing_total}.</p>
                )}
              </Card>

              <Card title="Next to air" note="7 days">
                {data.upcoming.length ? (
                  byDay(data.upcoming, now).map(([day, episodes]) => (
                    <section key={day} aria-label={day} className="not-first:mt-3">
                      <h3 className="text-label eyebrow text-faint">{day}</h3>
                      <ul>
                        {episodes.map((e) => (
                          <EpisodeRow
                            key={`${e.series}-${e.season}-${e.episode}`}
                            episode={e}
                            right={e.episode === 1 ? 'premiere' : e.air_date ? formatTime(e.air_date) : ''}
                          />
                        ))}
                      </ul>
                    </section>
                  ))
                ) : (
                  <p className="text-muted">Nothing airs in the coming week.</p>
                )}
              </Card>
            </div>
          </div>
          {overview && (
            <div className="mt-3.5 grid items-start gap-3.5 md:mt-5 md:gap-5 lg:grid-cols-2">
              <WatchingCard overview={overview} />
              <LibraryCard overview={overview} />
            </div>
          )}
          {(data.stale || overview?.stale || library.data?.stale) && <StaleNote />}
        </>
      )}
    </>
  )
}
