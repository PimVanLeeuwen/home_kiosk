import { rainSummary, WET_MM, type RainPoint } from '../../lib/rain'

/** Rain this heavy fills a bar; anything above looks the same. */
const TOP_MM = 3
const H = 36
const STEP = 6

/** The next two hours of rain in miniature: a bar per five minutes, taller as it gets heavier, low and grey while dry. */
export function RainBars({ points }: { points: RainPoint[] }) {
  if (!points.length) return null
  return (
    <svg role="img" aria-label={rainSummary(points)} viewBox={`0 0 ${points.length * STEP - 2} ${H}`} preserveAspectRatio="none" className="block h-9 w-full">
      {points.map((p, i) => {
        const wet = p.mm_per_hour >= WET_MM
        const h = wet ? 6 + Math.sqrt(Math.min(p.mm_per_hour, TOP_MM) / TOP_MM) * (H - 6) : 3
        return (
          <rect
            key={p.at}
            data-wet={wet || undefined}
            x={i * STEP}
            y={H - h}
            width={STEP - 2}
            height={h}
            fill={wet ? 'var(--color-data-blue)' : 'rgb(255 255 255 / 0.14)'}
          />
        )
      })}
    </svg>
  )
}
