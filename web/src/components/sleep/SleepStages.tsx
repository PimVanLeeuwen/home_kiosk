import { hm, ROWS, type StagePart } from '../../lib/sleep'

const toMinutes = (clock: string) => {
  const [h, m] = clock.split(':').map(Number)
  return h * 60 + m
}

/**
 * Last night's stages as a hypnogram: a row per stage (awake on top, deep at the bottom), each
 * stretch a capsule along the night, the hours as faint lines. Drawn in HTML so the labels keep
 * their size on a phone. Below: each stage's time and share.
 */
export function SleepStages({ stages }: { stages: StagePart[] }) {
  const total = stages.reduce((sum, s) => sum + s.minutes, 0)
  if (!stages.length || !total) return null
  const start = toMinutes(stages[0].start)
  const startAt = (i: number) => stages.slice(0, i).reduce((sum, s) => sum + s.minutes, 0)
  // Whole hours inside the night, as minutes after falling asleep.
  const hours: { at: number; label: string }[] = []
  for (let at = 60 - (start % 60); at < total; at += 60) {
    hours.push({ at, label: String(Math.floor(((start + at) % 1440) / 60)).padStart(2, '0') })
  }
  const pct = (minutes: number) => `${(minutes / total) * 100}%`
  const byStage = ROWS.map((row) => ({
    ...row,
    minutes: stages.filter((s) => s.stage === row.stage).reduce((sum, s) => sum + s.minutes, 0),
  }))
  const summary = byStage.map((r) => `${r.label} ${hm(r.minutes)}`).join(', ')

  return (
    <div>
      <div role="img" aria-label={`Sleep stages through the night: ${summary}`} className="grid grid-cols-[3.25rem_minmax(0,1fr)] gap-y-2.5">
        {ROWS.map((row) => (
          <div key={row.stage} className="contents">
            <span className="text-label text-faint">{row.label}</span>
            <div className="relative h-3">
              {hours.map((h) => (
                <span key={h.at} aria-hidden className="absolute -inset-y-1.5 w-px bg-grid" style={{ left: pct(h.at) }} />
              ))}
              {stages.map((s, i) =>
                s.stage === row.stage ? (
                  <span
                    key={i}
                    className="absolute inset-y-0 rounded-full"
                    style={{ left: pct(startAt(i)), width: `max(3px, ${pct(s.minutes)})`, background: row.color }}
                  />
                ) : null,
              )}
            </div>
          </div>
        ))}
        <span />
        <div aria-hidden className="relative h-4 text-label text-faint tabular-nums">
          {hours.map((h) => (
            <span key={h.at} className="absolute -translate-x-1/2" style={{ left: pct(h.at) }}>
              {h.label}
            </span>
          ))}
        </div>
      </div>
      <ul className="mt-4 grid grid-cols-2 gap-x-8 gap-y-2">
        {byStage.map((r) => (
          <li key={r.stage} className="flex items-baseline gap-2 whitespace-nowrap">
            <span aria-hidden className="size-2.5 shrink-0 rounded-full" style={{ background: r.color }} />
            <span className="text-small text-muted">{r.label}</span>
            <span className="ml-auto text-small font-medium tabular-nums">{hm(r.minutes)}</span>
            <span className="text-label text-faint tabular-nums">{Math.round((r.minutes / total) * 100)}%</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
