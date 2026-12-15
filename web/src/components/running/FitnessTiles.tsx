import { clock, raceName, ratioText, vo2Text, type Fitness, type Load } from '../../lib/running'
import type { Tone } from '../ui/tones'
import { StatTile, StatTiles } from '../ui/StatTile'

const SIX_WEEKS = 'in 6 wk'

const LOAD_TONE: Record<Load['word'], Tone> = { 'easing off': 'muted', building: 'up', high: 'warn', 'too much too soon': 'down' }

/** A change over six weeks beside its figure: green when better, red when worse. */
function change(value: number | null, text: string, better: boolean): { beside?: string; besideTone?: Tone } {
  if (value == null) return {}
  if (value === 0) return { beside: `same ${SIX_WEEKS}`, besideTone: 'muted' }
  return { beside: `${text} ${SIX_WEEKS}`, besideTone: better ? 'up' : 'down' }
}

/**
 * Load, VO2max and the predicted race (plan.md M28, COROS step 3b): the hub's load over both
 * watches, and COROS's own fitness, each with its word or change beside it as in the mockup.
 * Each tile shows once its figures are in; none, no row.
 */
export function FitnessTiles({ load, fitness }: { load?: Load | null; fitness?: Fitness | null }) {
  const vo2 = fitness?.vo2max
  const vo2Change = fitness?.vo2max_change ?? null
  const race = fitness?.race
  const count = [load, vo2 != null ? vo2 : null, race].filter((t) => t != null).length
  if (!count) return null
  return (
    <StatTiles label="Load and fitness" count={Math.max(count, 2) as 2 | 3}>
      {load && (
        <StatTile
          title="Load"
          figure={ratioText(load.ratio)}
          beside={load.word}
          besideTone={LOAD_TONE[load.word]}
          sub={load.without_hr ? `${load.without_hr} ${load.without_hr === 1 ? 'run' : 'runs'} without heart rate` : 'last 7 days against 4 weeks'}
        />
      )}
      {vo2 != null && (
        <StatTile
          title="VO2max"
          figure={vo2Text(vo2)}
          {...change(vo2Change, vo2Change != null ? vo2Text(vo2Change, true) : '', (vo2Change ?? 0) > 0)}
          sub="from COROS"
        />
      )}
      {race && (
        <StatTile
          title={`${raceName(race.name)} predicted`}
          figure={clock(race.seconds)}
          {...change(race.change_s, race.change_s != null ? `${race.change_s < 0 ? '−' : '+'}${clock(Math.abs(race.change_s))}` : '', (race.change_s ?? 0) < 0)}
          sub="from COROS"
        />
      )}
    </StatTiles>
  )
}
