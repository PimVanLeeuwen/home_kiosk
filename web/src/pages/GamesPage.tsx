import { Plus } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { CaseFront } from '../components/games/CaseFront'
import { FilterPill } from '../components/news/FilterPill'
import { PageHeader } from '../components/PageHeader'
import { Button } from '../components/ui/Button'
import { buttonClass } from '../components/ui/buttonStyles'
import { Surface } from '../components/ui/Card'
import { SearchField } from '../components/ui/SearchField'
import { Loading, PageUnavailable, StaleNote } from '../components/ui/states'
import { cn } from '../lib/cn'
import { filterGames, PLAYER_FILTERS, SIX_UP, type GameList, type PlayerFilter } from '../lib/games'
import { editGamePath, newGamePath } from '../lib/paths'
import { plural } from '../lib/recipes'
import { useApi } from '../lib/useApi'

/** To the form; as tall as a finger needs on the phone. */
function AddGame({ primary }: { primary?: boolean }) {
  return (
    <Link to={newGamePath} viewTransition className={cn(buttonClass(primary ? 'primary' : 'secondary'), 'pointer-coarse:min-h-11')}>
      <Plus aria-hidden="true" className="size-4" />
      Add a game
    </Link>
  )
}

/** Games (plan.md M42): the cabinet, each game as the front of its case; search and who plays. */
export function GamesPage() {
  const { data, error, loading, reload } = useApi<GameList>('/api/games')
  const [query, setQuery] = useState('')
  const [players, setPlayers] = useState<PlayerFilter>(null)
  // The form says here what it did.
  const notice = (useLocation().state as { notice?: string } | null)?.notice
  const shown = useMemo(() => filterGames(data?.games ?? [], query, players), [data, query, players])

  return (
    <>
      <PageHeader
        title="Games"
        subtitle={data && data.count > 0 ? plural(data.count, 'game') : undefined}
        actions={data && data.count > 0 && <AddGame />}
      />
      {notice && (
        <p role="status" className="mb-4 text-small text-up">
          {notice}
        </p>
      )}

      {loading && !data && <Loading what="the games" />}
      {error && !data && <PageUnavailable what="Games" plural detail={error.message} onRetry={reload} />}
      {data && (error || data.stale) && (
        <StaleNote banner>The hub did not answer just now; this is the list it had.</StaleNote>
      )}

      {data && data.count === 0 && (
        <Surface className="flex flex-col items-start gap-3">
          <p className="font-medium">No games yet</p>
          <p className="text-muted">Every game with its manual shows here, so the paper ones can leave the boxes.</p>
          <AddGame primary />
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
                  <Link to={editGamePath(game.id)} viewTransition className="pressable block h-full rounded-tile">
                    <CaseFront game={{ ...game, hasManual: !!game.manual }} className="h-full" />
                  </Link>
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
