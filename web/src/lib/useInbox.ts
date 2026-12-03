import { useState } from 'react'
import { ApiError, sendJson } from './api'
import { submission, type Inbox } from './inbox'
import { useApi } from './useApi'

export interface InboxState {
  data: Inbox | undefined
  error: Error | undefined
  busy: boolean
  /** The hub's reason when a write failed. */
  failed: string | undefined
  submit: (note: string, files: readonly File[]) => Promise<boolean>
  drop: (id: number) => Promise<boolean>
}

/** The waiting items with their writes, for the Inbox page and the Home card (plan.md M39). */
export function useInbox(): InboxState {
  const loaded = useApi<Inbox>('/api/inbox', 60_000)
  const [fresh, setFresh] = useState<Inbox>()
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState<string>()
  // A write answers with the whole inbox; keep it until the next poll is newer.
  const data = fresh && (!loaded.data || fresh.as_of >= loaded.data.as_of) ? fresh : loaded.data

  async function write(method: 'POST' | 'DELETE', path: string, body?: () => Promise<unknown>): Promise<boolean> {
    setBusy(true)
    setFailed(undefined)
    try {
      setFresh(await sendJson<Inbox>(method, path, body && (await body())))
      return true
    } catch (e) {
      setFailed(e instanceof ApiError ? e.message : 'A file could not be read.')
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
    submit: (note, files) => write('POST', '/api/inbox', () => submission(note, files)),
    drop: (id) => write('DELETE', `/api/inbox/${id}`),
  }
}
