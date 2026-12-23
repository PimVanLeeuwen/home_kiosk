import { PATHS } from '../../lib/paths'
import { clock, km, pace, type RunningOverview } from '../../lib/running'
import { RouteArt } from '../running/RouteArt'
import { SessionShape } from '../running/SessionShape'
import { CalmTile } from './CalmTile'

/**
 * Running on Today, on a day with a run or a session (plan.md M28): before the run, today's
 * session from Runna as its shape; after it, the run with its route in miniature.
 */
export function RunningTile({ data }: { data: RunningOverview | undefined }) {
  if (!data) return null
  const last = data.last
  const session = data.today.session
  if (data.today.ran && last)
    return (
      <CalmTile
        title="Ran today"
        to={PATHS.running}
        what="Running"
        figure={km(last.distance_m ?? 0)}
        unit="km"
        note={[last.pace_s_per_km != null && `${pace(last.pace_s_per_km)} /km`, clock(last.duration_s)].filter(Boolean).join(' · ')}
        stale={data.stale}
      >
        {last.route.length > 1 && <RouteArt points={last.route} width={100} height={100} pad={8} mini className="size-16" />}
      </CalmTile>
    )
  if (!session) return null
  return (
    <CalmTile
      title="Run today"
      to={PATHS.running}
      what="Running"
      figure={session.distance_m ? km(session.distance_m) : (session.estimate ?? session.name)}
      unit={session.distance_m ? 'km' : undefined}
      note={[session.name, session.time].filter(Boolean).join(' · ')}
      stale={data.stale}
    >
      {session.blocks.length > 0 && (
        <div className="max-w-40">
          <SessionShape blocks={session.blocks} label={`${session.name} as blocks, from warm-up to cool-down`} />
        </div>
      )}
    </CalmTile>
  )
}
