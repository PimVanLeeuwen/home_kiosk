import { dayDate, hm, isoDay, scoreTone, type Night } from '../../lib/sleep'
import { TONE_COLOR } from '../ui/tones'

const SLOTS = 14
const MOST_MIN = 10 * 60 // the bars' full height
const weekday = new Intl.DateTimeFormat('en-GB', { weekday: 'narrow' })
const long = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })

/**
 * The last fortnight, a capsule per night: its height the time asleep, its score above it, the
 * day it ended below; a dashed line at the week's average. A night without data is a faint stub.
 */
export function NightBars({ nights, today, averageMin }: { nights: Night[]; today: string; averageMin: number | null }) {
  const byDay = new Map(nights.map((n) => [n.day, n]))
  const end = dayDate(today)
  const slots = Array.from({ length: SLOTS }, (_, i) => {
    const d = new Date(end.getFullYear(), end.getMonth(), end.getDate() - (SLOTS - 1 - i))
    return { date: d, night: byDay.get(isoDay(d)) }
  })
  const height = (min: number) => `${Math.min(1, min / MOST_MIN) * 100}%`

  return (
    <div className="relative">
      <ul className="grid grid-cols-14 gap-1.5 sm:gap-2.5">
        {slots.map(({ date, night }, i) => {
          const last = i === SLOTS - 1
          const tone = scoreTone(night?.score ?? null)
          const name = night?.asleep_min != null
            ? `${long.format(date)}: score ${night.score}, ${hm(night.asleep_min)} asleep`
            : `${long.format(date)}: no sleep recorded`
          return (
            <li key={i} aria-label={name} className="grid grid-rows-[1rem_8rem_1rem] justify-items-center gap-1.5">
              <span className="text-label tabular-nums" style={{ color: tone ? TONE_COLOR[tone] : last ? 'var(--color-fg)' : 'var(--color-faint)' }}>
                {night?.score ?? ''}
              </span>
              <span className="relative flex w-full max-w-5 items-end">
                {night?.asleep_min != null ? (
                  <span
                    className="w-full rounded-full"
                    style={{ height: height(night.asleep_min), background: last ? 'var(--color-accent-line)' : 'color-mix(in srgb, var(--color-accent-line) 42%, transparent)' }}
                  />
                ) : (
                  <span className="h-1.5 w-full rounded-full bg-track" />
                )}
              </span>
              <span className={`text-label ${last ? 'text-fg' : 'text-faint'}`}>{weekday.format(date)}</span>
            </li>
          )
        })}
      </ul>
      {averageMin != null && (
        <span
          aria-hidden
          className="pointer-events-none absolute inset-x-0 border-t border-dashed border-line-strong"
          style={{ bottom: `calc(1rem + 0.375rem + ${Math.min(1, averageMin / MOST_MIN)} * 8rem)` }}
        />
      )}
    </div>
  )
}
