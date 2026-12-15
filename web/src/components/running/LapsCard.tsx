import { cn } from '../../lib/cn'
import { clock, km, ON_TARGET_S, pace, strideText, type LastRun, type Lap } from '../../lib/running'
import { Card } from '../ui/Card'
import { RepCapsules } from './RepCapsules'

/**
 * The last run's laps (COROS runs, plan.md M28 step 2): each with its pace, heart rate and form,
 * and when the watch followed Runna's session, each rep against the pace it asked for.
 */
export function LapsCard({ run }: { run: LastRun }) {
  const laps = run.laps ?? []
  if (laps.length === 0) return null
  const names = lapNames(laps, run.laps_matched ?? false)
  const hasTargets = laps.some((l) => l.target_s_per_km != null)
  const hasPower = laps.some((l) => l.power_w != null)
  return (
    <Card title="Laps" note={run.laps_matched && run.session ? `against Runna's ${run.session}` : `${laps.length} laps`}>
      {run.laps_matched && <RepCapsules laps={laps} />}
      <div className="-mx-1 overflow-x-auto">
        <table className="w-full text-small tabular-nums">
          <caption className="sr-only">The laps of the last run{run.laps_matched ? ", with Runna's target pace" : ''}</caption>
          <thead>
            <tr className="text-left text-faint">
              <th scope="col" className="px-1 pb-2 font-medium">Lap</th>
              <th scope="col" className="px-1 pb-2 text-right font-medium">Distance</th>
              <th scope="col" className="px-1 pb-2 text-right font-medium">Time</th>
              <th scope="col" className="px-1 pb-2 text-right font-medium">Pace</th>
              {hasTargets && <th scope="col" className="px-1 pb-2 text-right font-medium">Target</th>}
              <th scope="col" className="px-1 pb-2 text-right font-medium">HR</th>
              <th scope="col" className="hidden px-1 pb-2 text-right font-medium sm:table-cell">Cadence</th>
              <th scope="col" className="hidden px-1 pb-2 text-right font-medium sm:table-cell">Stride</th>
              {hasPower && <th scope="col" className="hidden px-1 pb-2 text-right font-medium sm:table-cell">Power</th>}
            </tr>
          </thead>
          <tbody>
            {laps.map((lap, i) => {
              const resting = lap.step === 'rest' || lap.intensity === 'rest'
              return (
                <tr key={lap.start_s + ':' + i} className={cn('border-t border-line-soft', resting && 'text-faint')}>
                  <th scope="row" className="px-1 py-2 text-left font-normal">{names[i]}</th>
                  <td className="px-1 py-2 text-right">{lap.metres ? `${km(lap.metres, 2)} km` : '·'}</td>
                  <td className="px-1 py-2 text-right">{lap.seconds != null ? clock(lap.seconds) : '·'}</td>
                  <td className="px-1 py-2 text-right font-semibold">{!resting && lap.pace_s_per_km != null ? pace(lap.pace_s_per_km) : '·'}</td>
                  {hasTargets && (
                    <td className="px-1 py-2 text-right">
                      <Target lap={lap} />
                    </td>
                  )}
                  <td className="px-1 py-2 text-right">{lap.avg_hr != null ? Math.round(lap.avg_hr) : '·'}</td>
                  <td className="hidden px-1 py-2 text-right sm:table-cell">{lap.cadence_spm != null ? Math.round(lap.cadence_spm) : '·'}</td>
                  <td className="hidden px-1 py-2 text-right sm:table-cell">{!resting && lap.stride_m != null ? strideText(lap.stride_m) : '·'}</td>
                  {hasPower && <td className="hidden px-1 py-2 text-right sm:table-cell">{lap.power_w != null ? `${Math.round(lap.power_w)} W` : '·'}</td>}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

/** The target pace and how far off it the lap was: green on it or faster, red slower. */
function Target({ lap }: { lap: Lap }) {
  if (lap.target_s_per_km == null) return <span className="text-faint">·</span>
  const off = lap.pace_s_per_km != null ? lap.pace_s_per_km - lap.target_s_per_km : null
  return (
    <span className="whitespace-nowrap">
      <span className="text-muted">{pace(lap.target_s_per_km)}</span>
      {off != null && (
        <span className={cn('ml-1.5', off <= ON_TARGET_S ? 'text-up' : 'text-down')}>
          {off === 0 ? '±0' : `${off > 0 ? '+' : '−'}${Math.abs(off)}`}
        </span>
      )}
    </span>
  )
}

/** "Warm-up", "Rep 1", "Rest", "Cool-down" when the laps were Runna's steps; else what the watch called them. */
function lapNames(laps: Lap[], matched: boolean): string[] {
  let reps = 0
  return laps.map((lap, i) => {
    if (matched && lap.step === 'work') return `Rep ${++reps}`
    if (matched && lap.step === 'easy') return i === 0 ? 'Warm-up' : 'Cool-down'
    if (lap.step === 'rest' || lap.intensity === 'rest') return 'Rest'
    if (lap.intensity === 'warmup') return 'Warm-up'
    if (lap.intensity === 'cooldown') return 'Cool-down'
    return `Lap ${i + 1}`
  })
}
