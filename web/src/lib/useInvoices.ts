import { useEffect, useState } from 'react'
import { ApiError, sendJson } from './api'
import type { InvoiceDraft, Invoices } from './invoices'
import { useApi } from './useApi'

export interface InvoicesState {
  data: Invoices | undefined
  error: Error | undefined
  busy: boolean
  /** The hub's reason when a write failed. */
  failed: string | undefined
  add: (draft: InvoiceDraft) => Promise<boolean>
  change: (id: number, draft: InvoiceDraft) => Promise<boolean>
  remove: (id: number) => Promise<boolean>
  markSent: (id: number, on: string) => Promise<boolean>
  markPaid: (id: number, on: string) => Promise<boolean>
  /** Files a sent invoice in Paperless now (Try again). */
  file: (id: number) => Promise<boolean>
}

/** How often the page asks while an invoice is being filed in Paperless. */
export const FILING_MS = 10_000

/** The invoices with their writes, for the Invoices page (plan.md M40). */
export function useInvoices(): InvoicesState {
  const loaded = useApi<Invoices>('/api/invoices', 300_000)
  const [fresh, setFresh] = useState<Invoices>()
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState<string>()
  // A write answers with the whole list; keep it until the next poll is newer.
  const data = fresh && (!loaded.data || fresh.as_of >= loaded.data.as_of) ? fresh : loaded.data
  // Quicker while a sent invoice is on its way to Paperless, so its link shows soon after.
  const filing = !!data?.invoices.some((i) => i.paperless === 'filing')
  const { reload } = loaded
  useEffect(() => {
    if (!filing) return
    const timer = window.setInterval(reload, FILING_MS)
    return () => window.clearInterval(timer)
  }, [filing, reload])

  async function write(method: 'POST' | 'PUT' | 'DELETE', path: string, body?: unknown): Promise<boolean> {
    setBusy(true)
    setFailed(undefined)
    try {
      setFresh(await sendJson<Invoices>(method, path, body))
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
    add: (draft) => write('POST', '/api/invoices', draft),
    change: (id, draft) => write('PUT', `/api/invoices/${id}`, draft),
    remove: (id) => write('DELETE', `/api/invoices/${id}`),
    markSent: (id, on) => write('POST', `/api/invoices/${id}/sent`, { on }),
    markPaid: (id, on) => write('POST', `/api/invoices/${id}/paid`, { on }),
    file: (id) => write('POST', `/api/invoices/${id}/file`, {}),
  }
}
