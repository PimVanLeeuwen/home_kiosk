/** Sleep from COROS (`/api/sleep`, collector/app/sleep.py). Days are wake-up days. */

export type Stage = 'awake' | 'rem' | 'light' | 'deep' | 'off' | 'active' | 'unclear'

export interface StagePart {
  start: string // "HH:MM"
  stage: Stage
  minutes: number
}

export interface Night {
  day: string
  score: number | null
  asleep_min: number | null
  in_bed_min: number | null
  deep_pct: number | null
  light_pct: number | null
  rem_pct: number | null
  awake_pct: number | null
  awake_min: number | null
  naps_min: number | null
  bed_at: string | null // local "YYYY-MM-DD HH:MM"
  woke_at: string | null
  hrv_ms: number | null
}

export interface SleepView {
  as_of: string
  stale: boolean
  connected: boolean
  last: (Night & { stages: StagePart[]; last_night: boolean }) | null
  nights: Night[]
  average: { nights: number; score: number | null; asleep_min: number | null; hrv_ms: number | null }
}

/** The stages as rows, top to bottom; the others (off, unclear) are left out of the chart. */
export const ROWS: { stage: Stage; label: string; color: string }[] = [
  { stage: 'awake', label: 'Awake', color: 'var(--color-data-amber)' },
  { stage: 'rem', label: 'REM', color: 'var(--color-data-blue)' },
  { stage: 'light', label: 'Light', color: 'var(--color-data-lavender)' },
  { stage: 'deep', label: 'Deep', color: 'var(--color-accent-line)' },
]

/** "6 h 10 min", "45 min". */
export function hm(minutes: number): string {
  if (minutes < 60) return `${minutes} min`
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`
}

/** "6h 10" for a tight place (a bar's label). */
export function hmShort(minutes: number): string {
  return `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, '0')}`
}

/** The clock time of a local "YYYY-MM-DD HH:MM". */
export const clockOf = (local: string | null) => (local ? local.slice(11, 16) : null)

/** A wake-up day as a local date (no time zone shift). */
export function dayDate(day: string): Date {
  const [y, m, d] = day.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export const isoDay = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

/** A score's tone: under 60 a warning, under 40 a problem. */
export function scoreTone(score: number | null): 'warn' | 'down' | undefined {
  if (score == null) return undefined
  if (score < 40) return 'down'
  if (score < 60) return 'warn'
  return undefined
}
