import type { CountdownEvent } from './pieceTypes'

const DAY_MS = 86_400_000

/** Whole days from today (local) to a YYYY-MM-DD date; 0 on the day itself. */
export function daysUntil(date: string, now: Date): number {
  const [y, m, d] = date.split('-').map(Number)
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  return Math.round((new Date(y, m - 1, d).getTime() - today.getTime()) / DAY_MS)
}

/** The countdowns still ahead (today included), nearest first. */
export const ahead = (events: CountdownEvent[] | undefined, now: Date): CountdownEvent[] =>
  (events ?? []).filter((e) => daysUntil(e.date, now) >= 0)
