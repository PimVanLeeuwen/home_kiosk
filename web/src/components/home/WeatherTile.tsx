import { PATHS } from '../../lib/paths'
import { rainShort } from '../../lib/rain'
import type { Weather } from '../../lib/types'
import { useApi } from '../../lib/useApi'
import { RainBars } from '../weather/RainBars'
import { CalmTile } from './CalmTile'

/** Outside right now on Today: the temperature and the next two hours of rain. */
export function WeatherTile() {
  const { data: w, error } = useApi<Weather>('/api/weather', 300_000)
  return (
    <CalmTile
      title="Weather"
      to={PATHS.weather}
      what="The weather"
      loading={!w}
      error={error}
      figure={w?.temperature != null ? `${Math.round(w.temperature)}°` : '–'}
      note={w && rainShort(w.rain)}
      stale={w?.stale}
    >
      {w && w.rain.length > 0 && <RainBars points={w.rain} />}
    </CalmTile>
  )
}
