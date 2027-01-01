import { useMemo, useState } from 'react'
import { CaseFront } from '../components/games/CaseFront'
import { FilterPill } from '../components/news/FilterPill'
import { PageHeader } from '../components/PageHeader'
import { Button } from '../components/ui/Button'
import { Surface } from '../components/ui/Card'
import { SearchField } from '../components/ui/SearchField'
import { Loading, PageUnavailable, StaleNote } from '../components/ui/states'
import { filterGames, PLAYER_FILTERS, SIX_UP, type GameList, type PlayerFilter } from '../lib/games'
import { plural } from '../lib/recipes'
import { useApi } from '../lib/useApi'

/** Games (plan.md M42): the cabinet, each game as the front of its case; search and who plays. */
export function GamesPage() {
  const { data, error, loading, reload } = useApi<GameList>('/api/games')
  const [query, setQuery] = useState('')
  const [players, setPlayers] = useState<PlayerFilter>(null)
  const shown = useMemo(() => filterGames(data?.games ?? [], query, players), [data, query, players])

  return (
    <>
      <PageHeader title="Games" subtitle={data && data.count > 0 ? plural(data.count, 'game') : undefined} />

      {loading && !data && <Loading what="the games" />}
      {error && !data && <PageUnavailable what="Games" plural detail={error.message} onRetry={reload} />}
      {data && (error || data.stale) && (
        <StaleNote banner>The hub did not answer just now; this is the list it had.</StaleNote>
      )}

      {data && data.count === 0 && (
        <Surface>
          <p className="font-medium">No games yet</p>
          <p className="text-muted">Every game with its manual shows here, so the paper ones can leave the boxes.</p>
        </Surface>
      )}

      {data && data.count > 0 && (
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
            <SearchField label="Search games" value={query} onChange={setQuery} placeholder="Search games" maxLength={60} className="lg:w-80 lg:shrink-0" />
            <div role="group" aria-label="Players" className="flex items-center gap-2">
              <span aria-hidden="true" className="text-small text-muted">
                Players
              </span>
              <FilterPill on={players === null} onClick={() => setPlayers(null)}>
                Any
              </FilterPill>
              {PLAYER_FILTERS.map((n) => (
                <FilterPill key={n} on={players === n} onClick={() => setPlayers(n)}>
                  {n === SIX_UP ? `${n}+` : n}
                </FilterPill>
              ))}
            </div>
          </div>

          {shown.length > 0 ? (
            <ul aria-label="Games" className="grid gap-[7px] sm:grid-cols-2 lg:grid-cols-3 lg:gap-2.5">
              {shown.map((game) => (
                <li key={game.id} className="min-w-0">
                  <CaseFront game={game} className="h-full" />
                </li>
              ))}
            </ul>
          ) : (
            <div className="flex flex-col items-start gap-3 py-2">
              <p className="text-muted">No games match.</p>
              <Button
                size="sm"
                onClick={() => {
                  setQuery('')
                  setPlayers(null)
                }}
              >
                Show all games
              </Button>
            </div>
          )}
        </div>
      )}
    </>
  )
}
