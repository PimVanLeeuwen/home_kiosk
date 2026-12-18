import { Link } from 'react-router'
import { PageHeader } from '../components/PageHeader'
import { NightBars } from '../components/sleep/NightBars'
import { SleepStages } from '../components/sleep/SleepStages'
import { Card, Surface } from '../components/ui/Card'
import { Pill } from '../components/ui/Pill'
import { StatTile, StatTiles } from '../components/ui/StatTile'
import { Loading, PageUnavailable, StaleNote } from '../components/ui/states'
import { formatAgo } from '../lib/format'
import { PATHS } from '../lib/paths'
import { clockOf, dayDate, hm, isoDay, scoreTone, type SleepView } from '../lib/sleep'
import { useApi } from '../lib/useApi'

const longDay = new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })

/** "+5 on the week", "-3 on the week": a night against the week's average. */
function against(value: number | null, average: number | null, unit = ''): string | undefined {
  if (value == null || average == null) return undefined
  const d = value - average
  return `${d > 0 ? '+' : ''}${d}${unit} on the week`
}

/**
 * Now's Sleep tab (2026-12-18): last night from the COROS watch, its stages through the night,
 * and the last fortnight. Dates are wake-up days, so "last night" is today's.
 */
export function SleepPage() {
  const { data, error, loading, reload } = useApi<SleepView>('/api/sleep', 300_000)
  const now = new Date()
  const today = isoDay(now)
  const last = data?.last
  const avg = data?.average

  return (
    <>
      <PageHeader
        title="Sleep"
        subtitle={last ? `${last.last_night ? 'Last night' : longDay.format(dayDate(last.day))}, from your COROS watch` : 'From your COROS watch'}
        status={data && (last?.last_night ? <Pill tone="accent">Last night in</Pill> : <Pill tone="muted">Last night not in yet</Pill>)}
      />
      {loading && !data && <Loading what="your sleep" />}
      {error && !data && <PageUnavailable what="Sleep" detail={error.message} onRetry={reload} />}
      {data?.stale && <StaleNote banner>COROS did not answer the last time: showing what the hub has.</StaleNote>}

      {data && !last && (
        <Surface className="max-w-xl">
          <p className="font-medium">{data.connected ? 'No sleep yet' : 'COROS is not connected'}</p>
          <p className="mt-1 text-muted">
            {data.connected ? (
              'Wear your watch to bed: the hub reads the night from COROS once you are up.'
            ) : (
              <>
                Connect COROS in <Link to={`${PATHS.settings}/running`} className="hit text-accent-fg hover:underline">Settings, Running</Link> to see
                your sleep here.
              </>
            )}
          </p>
        </Surface>
      )}

      {last && avg && (
        <>
          <StatTiles label="Last night" count={4}>
            <StatTile
              title="Sleep score"
              figure={last.score ?? '–'}
              tone={scoreTone(last.score)}
              sub={against(last.score, avg.score)}
            />
            <StatTile
              title="Asleep"
              figure={last.asleep_min != null ? hm(last.asleep_min) : '–'}
              sub={last.in_bed_min != null ? `${hm(last.in_bed_min)} in bed` : undefined}
            />
            <StatTile
              title="Bedtime"
              figure={clockOf(last.bed_at) ?? '–'}
              sub={last.woke_at ? `up at ${clockOf(last.woke_at)}` : undefined}
            />
            <StatTile title="HRV" figure={last.hrv_ms != null ? `${last.hrv_ms} ms` : '–'} sub={against(last.hrv_ms, avg.hrv_ms, ' ms')} />
          </StatTiles>

          <div className="grid gap-3.5 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)] lg:gap-5">
            {last.stages.length > 0 ? (
              <Card title="Through the night" note={last.bed_at && last.woke_at ? `${clockOf(last.bed_at)} to ${clockOf(last.woke_at)}` : undefined}>
                <SleepStages stages={last.stages} />
              </Card>
            ) : (
              <Card title="Through the night">
                <p className="text-muted">COROS has not sent this night's stages.</p>
              </Card>
            )}
            <Card title="Two weeks" note={avg.asleep_min != null ? `Dashed: ${hm(avg.asleep_min)}, the week's average` : undefined}>
              <NightBars nights={data.nights} today={today} averageMin={avg.asleep_min} />
            </Card>
          </div>
          <p className="mt-3 text-small text-faint">Read from COROS {formatAgo(data.as_of, now)}</p>
        </>
      )}
    </>
  )
}
