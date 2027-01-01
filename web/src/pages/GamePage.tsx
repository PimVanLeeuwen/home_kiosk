import { ArrowLeft, FileText, Pencil } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { CaseFront } from '../components/games/CaseFront'
import { ManualPages, PageThumbs } from '../components/games/ManualPages'
import { PageZoom } from '../components/games/PageZoom'
import { SharePdf } from '../components/games/SharePdf'
import { buttonClass } from '../components/ui/buttonStyles'
import { Surface } from '../components/ui/Card'
import { Loading, PageUnavailable, StaleNote } from '../components/ui/states'
import { ApiError } from '../lib/api'
import { cn } from '../lib/cn'
import { pdfUrl, type Game } from '../lib/games'
import { editGamePath, PATHS } from '../lib/paths'
import { useApi } from '../lib/useApi'

/** What came along to this address: what the form did, or where a page was tapped. */
interface Came {
  notice?: string
  /** Set when the page was zoomed from here, so closing it goes back. */
  zoomed?: boolean
  at?: [number, number]
}

/** A game (plan.md M42): its case front, and its manual to read. */
export function GamePage() {
  const id = useParams().id ?? ''
  const { data, error, loading, reload } = useApi<{ stale: boolean; game: Game }>(`/api/games/${encodeURIComponent(id)}`)
  const missing = error instanceof ApiError && error.status === 404
  return (
    <>
      <div className="mb-3.5 flex min-h-10 items-center justify-between gap-3">
        <Link to={PATHS.games} viewTransition className="hit inline-flex items-center gap-1.5 text-small text-muted hover:text-fg">
          <ArrowLeft aria-hidden="true" className="size-4" />
          Games
        </Link>
        {data && (
          <Link to={editGamePath(data.game.id)} viewTransition className={cn(buttonClass('secondary'), 'pointer-coarse:min-h-11')}>
            <Pencil aria-hidden="true" className="size-4" />
            Edit
          </Link>
        )}
      </div>
      {loading && !data && <Loading what="the game" />}
      {error && !data && (
        <PageUnavailable
          what="This game"
          detail={missing ? 'It may have been deleted.' : error.message}
          onRetry={missing ? undefined : reload}
        />
      )}
      {data && (error || data.stale) && <StaleNote banner>The hub did not answer just now; pages may be missing.</StaleNote>}
      {data && <GameView game={data.game} />}
    </>
  )
}

function GameView({ game }: { game: Game }) {
  const { manual } = game
  const navigate = useNavigate()
  const came = (useLocation().state ?? {}) as Came
  const [params] = useSearchParams()
  const [problem, setProblem] = useState<string>()
  useEffect(() => {
    document.title = `${game.name} · Home hub`
  }, [game.name])

  // The page shown full screen is in the address, so the phone's Back closes it.
  const asked = Number(params.get('page'))
  const zoomed = manual && Number.isInteger(asked) && asked >= 1 && asked <= manual.pages.length ? asked : undefined

  return (
    <>
      {came.notice && (
        <p role="status" className="mb-4 text-small text-up">
          {came.notice}
        </p>
      )}
      <div className="grid gap-4.5 lg:grid-cols-[300px_minmax(0,1fr)] lg:items-start lg:gap-8">
        <div className="grid gap-3 lg:sticky lg:top-0">
          <CaseFront heading game={{ ...game, hasManual: !!manual }} />
          {manual && (
            <div className="flex gap-2">
              <SharePdf game={game} manual={manual} onProblem={setProblem} />
              <a href={pdfUrl(game, manual)} target="_blank" rel="noreferrer" className={cn(buttonClass('secondary'), 'min-h-11 flex-1')}>
                <FileText aria-hidden="true" className="size-4" />
                Open PDF
              </a>
            </div>
          )}
          {problem && (
            <p role="alert" className="text-small text-down">
              {problem}
            </p>
          )}
          {manual && manual.pages.length > 1 && (
            <div className="hidden lg:block">
              <PageThumbs game={game} manual={manual} />
            </div>
          )}
        </div>
        {manual ? (
          <ManualPages
            game={game}
            manual={manual}
            onZoom={(n, at) => navigate({ search: `?page=${n}` }, { state: { zoomed: true, at } satisfies Came, preventScrollReset: true })}
          />
        ) : (
          <Surface className="flex flex-col items-start gap-3">
            <p className="font-medium">No manual yet</p>
            <p className="text-muted">Add its PDF, and it can be read here.</p>
            <Link to={editGamePath(game.id)} viewTransition className={buttonClass('primary')}>
              Add the manual
            </Link>
          </Surface>
        )}
      </div>
      {manual && zoomed && (
        <PageZoom
          game={game}
          manual={manual}
          n={zoomed}
          at={came.at ?? [0, 0]}
          onPage={(n) => navigate({ search: `?page=${n}` }, { replace: true, state: { zoomed: came.zoomed } satisfies Came })}
          onClose={() => (came.zoomed ? navigate(-1) : navigate({ search: '' }, { replace: true }))}
        />
      )}
    </>
  )
}
