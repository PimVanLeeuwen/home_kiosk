import { degrees, LEVEL } from '../../lib/air'
import { PATHS } from '../../lib/paths'
import type { Air } from '../../lib/types'
import { useApi } from '../../lib/useApi'
import { Co2Line } from '../air/Co2'
import { CalmTile } from './CalmTile'

/** The living room's air on Today (plan.md M17): the temperature, and the CO₂ with its word. */
export function AirTile() {
  const { data: air, error } = useApi<Air>('/api/air', 60_000)
  return (
    <CalmTile
      title="Air"
      to={PATHS.air}
      what="The air sensor"
      loading={!air}
      error={error}
      figure={air?.temperature != null ? `${degrees(air.temperature)}°` : '–'}
      unit={air?.co2 != null && `${air.co2} ppm`}
      note={
        air && !air.available ? (
          <span className="text-warn">The sensor is not answering</span>
        ) : (
          air?.level && <span className={`font-medium ${LEVEL[air.level].className}`}>{LEVEL[air.level].word}</span>
        )
      }
      stale={air?.stale}
    >
      {air?.co2 != null && air.level && <Co2Line ppm={air.co2} level={air.level} />}
    </CalmTile>
  )
}
