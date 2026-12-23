import { useState } from 'react'
import { ApiError, sendJson } from './api'
import type { DueReminder, Reminders } from './reminders'
import { useApi } from './useApi'

export interface RemindersState {
  data: Reminders | undefined
  error: Error | undefined
  busy: boolean
  /** The hub's reason when a write failed. */
  failed: string | undefined
  write: (method: 'POST' | 'PUT' | 'DELETE', path: string, body?: unknown) => Promise<boolean>
  /** Ticks one off for today, or back on. */
  toggle: (reminder: DueReminder) => void
}

/** The reminders with their writes, for the Reminders page and Your day on Home (plan.md M32). */
export function useReminders(): RemindersState {
  const loaded = useApi<Reminders>('/api/reminders', 60_000)
  const [fresh, setFresh] = useState<Reminders>()
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState<string>()
  // A write answers with the whole list; keep it until the next poll is newer.
  const data = fresh && (!loaded.data || fresh.as_of >= loaded.data.as_of) ? fresh : loaded.data

  async function write(method: 'POST' | 'PUT' | 'DELETE', path: string, body?: unknown): Promise<boolean> {
    setBusy(true)
    setFailed(undefined)
    try {
      setFresh(await sendJson<Reminders>(method, path, body))
      return true
    } catch (e) {
      setFailed(e instanceof ApiError ? e.message : 'The hub API is not answering.')
      return false
    } finally {
      setBusy(false)
    }
  }

  return {
    data,
    error: loaded.error,
    busy,
    failed,
    write,
    toggle: (r) => data && void write('POST', `/api/reminders/${r.id}/done`, { day: data.today, done: !r.done }),
  }
}
