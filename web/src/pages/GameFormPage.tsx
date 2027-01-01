import { useNavigate, useParams } from 'react-router'
import { GameForm } from '../components/games/GameForm'
import { PageHeader } from '../components/PageHeader'
import { Loading, PageUnavailable } from '../components/ui/states'
import { ApiError, sendJson } from '../lib/api'
import type { Game } from '../lib/games'
import { PATHS } from '../lib/paths'
import { useApi } from '../lib/useApi'

/** Back to the list, which says what happened. */
function useBackToList() {
  const navigate = useNavigate()
  return (notice?: string) => navigate(PATHS.games, { state: notice ? { notice } : undefined, viewTransition: true })
}

/** Add a game with its manual (plan.md M42). */
export function NewGamePage() {
  const back = useBackToList()
  return (
    <>
      <PageHeader title="Add a game" />
      <GameForm
        onSave={async (body) => {
          const saved = await sendJson<Game>('POST', '/api/games', body)
          back(`Added "${saved.name}".`)
        }}
        onCancel={() => back()}
      />
    </>
  )
}

/** Change a game, replace its manual, or delete it. */
export function EditGamePage() {
  const api = `/api/games/${encodeURIComponent(useParams().id ?? '')}`
  const { data, error, loading, reload } = useApi<{ game: Game }>(api)
  const back = useBackToList()
  const missing = error instanceof ApiError && error.status === 404
  return (
    <>
      <PageHeader title="Edit game" />
      {loading && !data && <Loading what="the game" />}
      {error && !data && (
        <PageUnavailable
          what="This game"
          detail={missing ? 'It may have been deleted.' : error.message}
          onRetry={missing ? undefined : reload}
        />
      )}
      {data && (
        <GameForm
          game={data.game}
          onSave={async (body) => {
            const saved = await sendJson<Game>('PUT', api, body)
            back(`Saved "${saved.name}".`)
          }}
          onDelete={async () => {
            await sendJson('DELETE', api)
            back(`Deleted "${data.game.name}".`)
          }}
          onCancel={() => back()}
        />
      )}
    </>
  )
}
