import { cn } from '../../lib/cn'
import { hoursOf, isPast, ribbonX } from '../../lib/today'
import type { CalendarEvent } from '../../lib/types'

/** The day from 07:00 to 23:00 as a ribbon: each event in its calendar's colour, past ones dimmed, and a glowing now line. */
export function DayRibbon({ events, now }: { events: CalendarEvent[]; now: Date }) {
  return (
    <div className="relative">
      <div role="img" aria-label="The day from 07:00 to 23:00" className="relative h-3 rounded-full bg-white/5">
        {events.map((e, i) => {
          const from = ribbonX(hoursOf(e.start!))
          const to = ribbonX(e.end ? hoursOf(e.end) : hoursOf(e.start!) + 0.25)
          const past = isPast(e, now)
          return (
            <i
              key={`${e.calendar_id}-${i}`}
              data-past={past || undefined}
              style={{ left: `${from}%`, width: `${Math.max(1, to - from)}%`, backgroundColor: e.color, boxShadow: past ? 'none' : `0 0 8px ${e.color}88` }}
              className={cn('absolute inset-y-0.5 block rounded-full', past ? 'opacity-30' : 'opacity-85')}
            />
          )
        })}
        <b
          style={{ left: `${ribbonX(now.getHours() + now.getMinutes() / 60)}%` }}
          className="absolute -inset-y-1 -ml-px block w-0.5 rounded-tag bg-white shadow-[0_0_8px_#fff,0_0_14px_--alpha(var(--color-accent-fg)/90%)]"
        />
      </div>
      <p aria-hidden="true" className="mt-1 flex justify-between text-label text-faint">
        <span>07:00</span>
        <span>12:00</span>
        <span>17:00</span>
        <span>23:00</span>
      </p>
    </div>
  )
}
