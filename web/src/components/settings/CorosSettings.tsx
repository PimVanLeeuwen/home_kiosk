import { useState } from 'react'
import { ApiError, sendJson } from '../../lib/api'
import { browser } from '../../lib/browser'
import { cn } from '../../lib/cn'
import { formatAgo, formatWhen } from '../../lib/format'
import { pace } from '../../lib/running'
import { useApi } from '../../lib/useApi'
import { Surface } from '../ui/Card'
import { Loading, Unavailable } from '../ui/states'
import { buttonClass, primaryButtonClass } from './fields'

export interface CorosStatus {
  state: 'off' | 'connected'
  connected_at: string | null
  last_poll: string | null
  last_run: string | null
  runs_kept: number
  error: string | null
  /** COROS's daily figures as last read (null before the first read). */
  figures?: CorosFigures | null
}

export interface CorosFigures {
  resting_hr: number | null
  vo2max: number | null
  level: number | null
  threshold_s_per_km: number | null
  predictions: Partial<Record<'5k' | '10k' | 'half' | 'marathon', number>>
}

/**
 * Runs from the COROS watch (plan.md M28): signing in at COROS's own login, which sends the
 * browser back here (as Spotify does), then the hub looks for new runs every quarter hour. Health
 * Auto Export keeps sending the Apple Watch's runs beside it; a run that comes both ways is kept
 * once.
 */
export function CorosSettings() {
  const loaded = useApi<CorosStatus>('/api/coros')
  const [answer, setAnswer] = useState<CorosStatus>()
  const [seen, setSeen] = useState(loaded.data)
  const [busy, setBusy] = useState<string>()
  const [message, setMessage] = useState<{ ok: boolean; text: string }>()
  const onTsNet = typeof location !== 'undefined' && location.hostname.endsWith('.ts.net')
  // An action's answer shows until the next load, which is newer.
  if (loaded.data !== seen) {
    setSeen(loaded.data)
    setAnswer(undefined)
  }
  const shown = answer ?? loaded.data
  const back = new URLSearchParams(location.search).get('coros') === 'connected' && shown?.state === 'connected' && !message

  async function act(what: string, path: string) {
    setBusy(what)
    setMessage(undefined)
    try {
      if (what === 'connect') {
        browser.go((await sendJson<{ url: string }>('POST', path, {})).url)
        return // the page leaves for COROS
      }
      if (what === 'check') {
        const done = await sendJson<{ kept: number; status: CorosStatus }>('POST', path, {})
        setAnswer(done.status)
        setMessage({ ok: !done.status.error, text: done.status.error ? done.status.error : found(done.kept) })
      } else {
        setAnswer(await sendJson<CorosStatus>('POST', path, {}))
      }
    } catch (err) {
      setMessage({ ok: false, text: err instanceof ApiError ? err.message : 'COROS could not be reached.' })
    }
    setBusy(undefined)
  }

  if (!shown) return loaded.error ? <Unavailable what="COROS" /> : <Loading />
  return (
    <Surface>
      <h3 className="font-medium">{shown.state === 'connected' ? 'COROS is connected' : 'COROS'}</h3>
      {shown.state === 'off' && (
        <>
          <p className="mt-1 text-small text-muted">
            Your runs from the COROS watch, with their route, laps, cadence and power, looked for every 15 minutes. Sign in once
            with your COROS account; COROS sends you back here. The hub only reads, and your Apple Watch runs keep coming in as
            before.
          </p>
          {!onTsNet && <p className="mt-1 text-small text-warn">Connect from the hub's ts.net address: COROS returns there.</p>}
          <Actions>
            <button type="button" disabled={busy != null} onClick={() => act('connect', '/api/coros/connect')} className={primaryButtonClass}>
              {busy === 'connect' ? 'Going to COROS…' : 'Connect COROS'}
            </button>
          </Actions>
        </>
      )}
      {shown.state === 'connected' && (
        <>
          <p className="mt-1 text-small text-muted">{summary(shown)}</p>
          {shown.figures !== undefined && <p className="mt-1 text-small text-faint">{figures(shown.figures)}</p>}
          <Actions>
            <button type="button" disabled={busy != null} onClick={() => act('check', '/api/coros/check')} className={buttonClass}>
              {busy === 'check' ? 'Looking…' : 'Look for new runs'}
            </button>
            <button type="button" disabled={busy != null} onClick={() => act('disconnect', '/api/coros/disconnect')} className={buttonClass}>
              Disconnect
            </button>
          </Actions>
        </>
      )}
      {back && (
        <p role="status" className="mt-3 text-small text-up">
          COROS is connected.
        </p>
      )}
      {message ? (
        <p role={message.ok ? 'status' : 'alert'} className={cn('mt-3 text-small', message.ok ? 'text-up' : 'text-down')}>
          {message.text}
        </p>
      ) : (
        shown.error && (
          <p role="alert" className="mt-3 text-small text-warn">
            {capital(shown.error)}.
          </p>
        )
      )}
    </Surface>
  )
}

function Actions({ children }: { children: React.ReactNode }) {
  return <div className="mt-3 flex flex-wrap items-center gap-3">{children}</div>
}

function summary(s: CorosStatus): string {
  const looked = s.last_poll ? `Looked ${formatAgo(s.last_poll)}` : 'Not looked yet; the first look is within 15 minutes'
  const ran = s.last_run ? `; the last new run came in ${formatWhen(s.last_run)}` : ''
  const count = s.runs_kept ? ` ${s.runs_kept} ${s.runs_kept === 1 ? 'run' : 'runs'} from COROS so far.` : ''
  return `${looked}${ran}.${count}`
}

const decimal = new Intl.NumberFormat('nl-NL', { maximumFractionDigits: 1 })

/** What the hub read of COROS's daily figures, so a misread shows. */
function figures(f: CorosFigures | null | undefined): string {
  if (!f) return "COROS's daily figures are read every 3 hours; none read yet."
  const parts = [
    f.resting_hr != null && `resting heart rate ${Math.round(f.resting_hr)} bpm`,
    f.vo2max != null && `VO2max ${decimal.format(f.vo2max)}`,
    f.level != null && `running level ${decimal.format(f.level)}`,
    f.threshold_s_per_km != null && `threshold pace ${pace(f.threshold_s_per_km)} /km`,
  ].filter(Boolean)
  const races = Object.keys(f.predictions).length
  if (races) parts.push(`${races} race ${races === 1 ? 'prediction' : 'predictions'}`)
  return parts.length ? `Read from COROS: ${parts.join(', ')}.` : 'COROS gave no daily figures yet: they come once the watch has some nights and runs.'
}

function found(kept: number): string {
  return kept ? `${kept} new ${kept === 1 ? 'run' : 'runs'} kept.` : 'No new runs.'
}

const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)
