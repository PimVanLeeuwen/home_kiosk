import { useState } from 'react'
import { ApiError, sendJson } from '../../lib/api'
import { cn } from '../../lib/cn'
import { formatAgo, formatTime, formatWhen } from '../../lib/format'
import { useApi } from '../../lib/useApi'
import { Surface } from '../ui/Card'
import { Loading, Unavailable } from '../ui/states'
import { buttonClass, primaryButtonClass } from './fields'

export interface CorosStatus {
  state: 'off' | 'waiting' | 'connected'
  user_code: string | null
  verify_url: string | null
  code_until: string | null
  connected_at: string | null
  last_poll: string | null
  last_run: string | null
  runs_kept: number
  error: string | null
}

/** While a code waits, the state is asked every few seconds: the hub then asks COROS once. */
const WAITING_MS = 3000

/**
 * Runs from the COROS watch (plan.md M28): signing in with a code on COROS's own page, then
 * the hub looks for new runs every quarter hour. Health Auto Export keeps sending the Apple
 * Watch's runs beside it; a run that comes both ways is kept once.
 */
export function CorosSettings() {
  const [waiting, setWaiting] = useState(false)
  const loaded = useApi<CorosStatus>('/api/coros', waiting ? WAITING_MS : undefined)
  const [answer, setAnswer] = useState<CorosStatus>()
  const [seen, setSeen] = useState(loaded.data)
  const [busy, setBusy] = useState<string>()
  const [message, setMessage] = useState<{ ok: boolean; text: string }>()
  // An action's answer shows until the next load, which is newer.
  if (loaded.data !== seen) {
    setSeen(loaded.data)
    setAnswer(undefined)
  }
  const shown = answer ?? loaded.data
  if (shown && (shown.state === 'waiting') !== waiting) setWaiting(shown.state === 'waiting')

  async function act(what: string, path: string) {
    setBusy(what)
    setMessage(undefined)
    try {
      if (what === 'check') {
        const done = await sendJson<{ kept: number; status: CorosStatus }>('POST', path, {})
        setAnswer(done.status)
        setMessage({ ok: !done.status.error, text: done.status.error ? done.status.error : found(done.kept) })
      } else {
        setAnswer(await sendJson<CorosStatus>('POST', path, {}))
      }
    } catch (err) {
      setMessage({ ok: false, text: err instanceof ApiError ? err.message : 'COROS could not be reached.' })
    } finally {
      setBusy(undefined)
    }
  }

  if (!shown) return loaded.error ? <Unavailable what="COROS" /> : <Loading />
  return (
    <Surface>
      <h3 className="font-medium">
        {shown.state === 'connected' ? 'COROS is connected' : shown.state === 'waiting' ? 'Sign in at COROS' : 'COROS'}
      </h3>
      {shown.state === 'off' && (
        <>
          <p className="mt-1 text-small text-muted">
            Your runs from the COROS watch, with their route, laps, cadence and power, looked for every 15 minutes. Sign in once
            with a code on COROS's own page; the hub only reads, and your Apple Watch runs keep coming in as before.
          </p>
          <Actions>
            <button type="button" disabled={busy != null} onClick={() => act('connect', '/api/coros/connect')} className={primaryButtonClass}>
              {busy === 'connect' ? 'Asking COROS…' : 'Connect COROS'}
            </button>
          </Actions>
        </>
      )}
      {shown.state === 'waiting' && shown.user_code && (
        <>
          <p className="mt-1 text-small text-muted">Open COROS's page, sign in with your COROS account and enter this code:</p>
          <p className="mt-3 font-mono text-stat font-semibold tracking-[0.12em]">
            {shown.user_code}
          </p>
          <p className="mt-1 text-small text-faint">
            It works until {formatTime(shown.code_until!)}. This page notices by itself once you have signed in.
          </p>
          <Actions>
            <a href={shown.verify_url!} target="_blank" rel="noreferrer" className={primaryButtonClass}>
              Open COROS's page
            </a>
            <button type="button" disabled={busy != null} onClick={() => act('cancel', '/api/coros/disconnect')} className={buttonClass}>
              Cancel
            </button>
          </Actions>
        </>
      )}
      {shown.state === 'connected' && (
        <>
          <p className="mt-1 text-small text-muted">{summary(shown)}</p>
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

function found(kept: number): string {
  return kept ? `${kept} new ${kept === 1 ? 'run' : 'runs'} kept.` : 'No new runs.'
}

const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)
