import type { Load } from '../../lib/running'
import { Card } from '../ui/Card'
import { TrendChart } from './TrendChart'

const FITNESS = 'var(--color-data-violet)'
const FATIGUE = 'var(--color-data-amber)'

/** A centred three-day average, as the mockup draws them: a run's day is a bump, not a spike. */
const calm = (xs: number[]) =>
  xs.map((_, i) => {
    const near = xs.slice(Math.max(0, i - 1), i + 2)
    return near.reduce((a, b) => a + b, 0) / near.length
  })

/**
 * The load over six weeks (plan.md M28, as in the COROS mockup): fitness (the daily load's slow
 * average, violet) and fatigue (its quick one, amber); where fatigue runs above fitness the
 * gap glows amber. From each run's heart rate, both watches.
 */
export function LoadCard({ load }: { load?: Load | null }) {
  const chart = load?.chart
  if (!chart || chart.fitness.length < 2) return null
  return (
    <Card title="Load" note="six weeks">
      <div className="mb-1 flex justify-end gap-4 text-label">
        <span style={{ color: FITNESS }}>fitness</span>
        <span style={{ color: FATIGUE }}>fatigue</span>
      </div>
      <TrendChart
        series={[
          { name: 'fitness', values: calm(chart.fitness), color: FITNESS },
          { name: 'fatigue', values: calm(chart.fatigue), color: FATIGUE },
        ]}
        gap
        height={120}
        label={`Fitness and fatigue over six weeks: fatigue ${chart.fatigue.at(-1)! > chart.fitness.at(-1)! ? 'above' : 'below'} fitness today`}
      />
    </Card>
  )
}
