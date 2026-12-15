import { clock, raceName, ratioText, vo2Text, type Fitness, type Load } from '../../lib/running'
import { StatTile, StatTiles } from '../ui/StatTile'

const SIX_WEEKS = 'in 6 weeks'

function loadSub(load: Load): string {
  const missing = load.without_hr ? ` · ${load.without_hr} ${load.without_hr === 1 ? 'run' : 'runs'} without heart rate` : ''
  return `${load.word}${missing}`
}

function raceSub(change: number | null): string | undefined {
  if (change == null) return undefined
  if (change === 0) return `the same ${SIX_WEEKS}`
  return `${clock(Math.abs(change))} ${change < 0 ? 'faster' : 'slower'} ${SIX_WEEKS}`
}

/**
 * Load, VO2max and the predicted race (plan.md M28, COROS step 3b): the hub's load over both
 * watches, and COROS's own fitness. Each tile shows once its figures are in; none, no row.
 */
export function FitnessTiles({ load, fitness }: { load?: Load | null; fitness?: Fitness | null }) {
  const vo2 = fitness?.vo2max
  const race = fitness?.race
  const count = [load, vo2 != null ? vo2 : null, race].filter((t) => t != null).length
  if (!count) return null
  return (
    <StatTiles label="Load and fitness" count={Math.max(count, 2) as 2 | 3}>
      {load && (
        <StatTile
          title="Load"
          figure={ratioText(load.ratio)}
          tone={load.word === 'too much too soon' ? 'down' : load.word === 'high' ? 'warn' : undefined}
          sub={<span title="The last 7 days against the weekly average of the last 4 weeks, from each run's heart rate">{loadSub(load)}</span>}
        />
      )}
      {vo2 != null && (
        <StatTile
          title="VO2max"
          figure={vo2Text(vo2)}
          sub={fitness?.vo2max_change != null ? (fitness.vo2max_change ? `${vo2Text(fitness.vo2max_change, true)} ${SIX_WEEKS}` : `the same ${SIX_WEEKS}`) : 'from COROS'}
        />
      )}
      {race && <StatTile title={`${raceName(race.name)} predicted`} figure={clock(race.seconds)} sub={raceSub(race.change_s) ?? 'from COROS'} />}
    </StatTiles>
  )
}
