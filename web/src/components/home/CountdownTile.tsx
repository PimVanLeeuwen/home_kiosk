import { ahead, daysUntil } from '../../lib/countdown'
import type { Countdowns } from '../../lib/pieceTypes'
import { CalmTile } from './CalmTile'

const dayLine = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })

/** Beads at most: beyond a month they all look the same. */
const MOST = 30

/** The nearest countdown on Today: the days left, what to, and a bead for each day in its calendar's colour. */
export function CountdownTile({ data, now }: { data: Countdowns | undefined; now: Date }) {
  const first = ahead(data?.events, now)[0]
  if (!first) return null
  const days = daysUntil(first.date, now)
  const [y, m, d] = first.date.split('-').map(Number)
  return (
    <CalmTile
      title="Countdown"
      what="The countdown"
      figure={days === 0 ? 'Today' : days}
      unit={days > 0 && (days === 1 ? 'day to' : 'days to')}
      note={
        <>
          <span className="font-medium text-fg">{first.title}</span> · {dayLine.format(new Date(y, m - 1, d))}
        </>
      }
      stale={data?.stale}
    >
      {days > 0 && (
        <span aria-hidden="true" className="flex flex-wrap gap-1">
          {Array.from({ length: Math.min(MOST, days) }, (_, i) => (
            <i key={i} data-bead className="block size-1.5 rounded-full" style={{ background: first.colour }} />
          ))}
        </span>
      )}
    </CalmTile>
  )
}
