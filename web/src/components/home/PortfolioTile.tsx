import { formatSignedPct } from '../../lib/format'
import { PATHS } from '../../lib/paths'
import { dayMove } from '../../lib/portfolio'
import type { PortfolioFull } from '../../lib/portfolioTypes'
import { useApi } from '../../lib/useApi'
import { Sparkline } from '../ui/Sparkline'
import { CalmTile } from './CalmTile'

const tone = (n: number) => (n > 0 ? 'text-up' : n < 0 ? 'text-down' : 'text-muted')

/** The portfolio on Today in percentages only: today's move, and the last 30 days as a line. */
export function PortfolioTile() {
  const { data, error } = useApi<PortfolioFull>('/api/portfolio', 300_000)
  const history = data?.history ?? []
  const first = history[0]?.v
  const last = history.at(-1)?.v
  const month = first && last != null ? ((last - first) / first) * 100 : null
  const today = data ? dayMove(data).pct : 0
  return (
    <CalmTile
      title="Portfolio"
      to={PATHS.portfolio}
      what="The portfolio"
      loading={!data}
      error={error}
      figure={<span className={tone(today)}>{formatSignedPct(today)}</span>}
      unit="today"
      note={month != null && `${formatSignedPct(month)} in 30 days`}
      stale={data?.stale}
    >
      {history.length > 1 && (
        <Sparkline values={history.map((p) => p.v)} label="Portfolio, last 30 days" tone={month != null && month < 0 ? 'down' : 'up'} className="h-9" />
      )}
    </CalmTile>
  )
}
