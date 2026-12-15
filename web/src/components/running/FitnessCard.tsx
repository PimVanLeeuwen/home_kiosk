import { pace, vo2Text, type Trend } from '../../lib/running'
import { Card } from '../ui/Card'
import { TrendChart } from './TrendChart'

const month = new Intl.DateTimeFormat('en-GB', { month: 'long' })

/**
 * Fitness over half a year (plan.md M28, COROS step 3c), drawn as in the mockup: COROS's
 * VO2max and the hub's easy pace at one heart rate (both watches, faster drawn higher) as
 * smooth glowing curves, the threshold pace and the latest easy pace under them.
 */
export function FitnessCard({ trend }: { trend?: Trend | null }) {
  if (!trend) return null
  const vo2 = trend.vo2max.map(([, v]) => v)
  const easy = trend.easy
  const paces = easy?.weeks.map(([, p]) => p) ?? []
  const threshold = trend.threshold.at(-1)?.[1]
  const from = (values: number[], show: (v: number) => string) =>
    values.length > 1 ? `${show(values[0])} to ${show(values[values.length - 1])}` : show(values[0])
  const facts = [
    threshold != null ? `Threshold pace ${pace(threshold)} /km` : null,
    easy && paces.length > 0 ? `easy pace at ${easy.bpm} bpm ${pace(paces[paces.length - 1])}` : null,
    vo2.length === 1 ? `VO2max ${vo2Text(vo2[0])}` : null,
  ].filter(Boolean)
  return (
    <Card title="Fitness" note={`since ${month.format(new Date(trend.since))}`}>
      <div className="grid gap-4 md:grid-cols-2">
        {vo2.length > 1 && (
          <TrendChart
            series={[{ name: 'VO2max', values: vo2, color: 'var(--color-up)', fill: true }]}
            caption={`VO2max ${from(vo2, vo2Text)}`}
            label={`VO2max by week, ${from(vo2, vo2Text)}`}
          />
        )}
        {easy && paces.length > 1 && (
          <TrendChart
            // Faster is better: drawn higher.
            series={[{ name: 'Easy pace', values: paces.map((p) => -p), color: 'var(--color-data-blue)', fill: true }]}
            caption={`Easy pace at ${easy.bpm} bpm ${from(paces, pace)} /km`}
            label={`Easy pace at ${easy.bpm} bpm by week, ${from(paces, pace)} a km`}
          />
        )}
      </div>
      {facts.length > 0 && (
        <p className="mt-3 text-small text-muted">
          {facts.join(' · ').replace(/^./, (c) => c.toUpperCase())}
        </p>
      )}
    </Card>
  )
}
