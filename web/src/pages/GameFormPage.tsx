import { useNavigate, useParams } from 'react-router'
import { GameForm } from '../components/games/GameForm'
import { PageHeader } from '../components/PageHeader'
import { Loading, PageUnavailable } from '../components/ui/states'
import { ApiError, sendJson } from '../lib/api'
import type { Game } from '../lib/games'
import { gamePath, PATHS } from '../lib/paths'
import { useApi } from '../lib/useApi'

/** To the list or a game's page, which says what happened. The form leaves the history. */
function useLeave() {
  const navigate = useNavigate()
  return (to: string, notice?: string) =>
    navigate(to, { replace: true, state: notice ? { notice } : undefined, viewTransition: true })
}

/** Add a game with its manual (plan.md M42). */
export function NewGamePage() {
  const leave = useLeave()
  return (
    <>
      <PageHeader title="Add a game" />
      <GameForm
        onSave={async (body) => {
          const saved = await sendJson<Game>('POST', '/api/games', body)
          leave(gamePath(saved.id), `Added "${saved.name}".`)
        }}
        onCancel={() => leave(PATHS.games)}
      />
    </>
  )
}

/** Change a game, replace its manual, or delete it. */
export function EditGamePage() {
  const api = `/api/games/${encodeURIComponent(useParams().id ?? '')}`
  const { data, error, loading, reload } = useApi<{ game: Game }>(api)
  const leave = useLeave()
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
            leave(gamePath(saved.id), `Saved "${saved.name}".`)
          }}
          onDelete={async () => {
            await sendJson('DELETE', api)
            leave(PATHS.games, `Deleted "${data.game.name}".`)
          }}
          onCancel={() => leave(gamePath(data.game.id))}
        />
      )}
    </>
  )
}
