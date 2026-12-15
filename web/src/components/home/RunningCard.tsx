import { clock, km, pace, ratioText, type RunningOverview } from '../../lib/running'
import { RouteArt } from '../running/RouteArt'
import { SessionShape } from '../running/SessionShape'
import { Card } from '../ui/Card'
import { PATHS } from '../../lib/paths'

/**
 * Running on Home on a day with a run or a session (plan.md M28): before the
 * run, today's session from Runna as its shape; after it, the run with its
 * route in miniature.
 */
export function RunningCard({ data }: { data: RunningOverview | undefined }) {
  if (!data) return null
  const last = data.last
  const session = data.today.session
  // COROS step 3b: the hub's load this week, once it can tell.
  const load = data.load && <p className="mt-0.5 text-small text-faint">Load this week {ratioText(data.load.ratio)}, {data.load.word}</p>
  if (data.today.ran && last) {
    return (
      <Card title="Ran today" link={{ to: PATHS.running, label: 'Running' }}>
        <div className="grid grid-cols-[96px_minmax(0,1fr)] items-center gap-4">
          <span className="grid aspect-square place-items-center rounded-tile bg-[radial-gradient(80%_80%_at_50%_50%,#15131f,#08080c)]">
            <RouteArt points={last.route} width={120} height={120} pad={12} mini className="size-full" />
          </span>
          <div>
            <p className="text-display leading-none font-semibold tracking-tight">
              {km(last.distance_m ?? 0)}
              <small className="ml-1 text-small font-medium text-muted">km</small>
            </p>
            <p className="mt-1.5 text-small text-muted tabular-nums">
              {[last.pace_s_per_km != null ? `${pace(last.pace_s_per_km)} /km` : null, clock(last.duration_s)].filter(Boolean).join(' · ')}
            </p>
            {session && <p className="mt-0.5 text-small text-faint">Runna: {session.name}</p>}
            {load}
          </div>
        </div>
      </Card>
    )
  }
  if (!session) return null
  return (
    <Card title={`Today: ${session.name}`} link={{ to: PATHS.running, label: 'Running' }}>
      <SessionShape blocks={session.blocks} label={`${session.name} as blocks, from warm-up to cool-down`} />
      <p className="mt-2 text-small text-muted">
        {[session.distance_m ? `${km(session.distance_m)} km` : null, session.estimate, session.time].filter(Boolean).join(' · ')}
      </p>
      {load}
    </Card>
  )
}
