import { BadgeCheck, FileDown, FileText, Pencil, Send, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { cn } from '../../lib/cn'
import { deletable, euro, pdfPath, quarterText, statusText, todayIso, type Invoice } from '../../lib/invoices'
import { Button } from '../ui/Button'
import { inlineInputClass } from '../ui/fieldStyles'
import { RowActions, type RowAction } from '../ui/RowActions'
import { Tag } from '../ui/Tag'
import type { Tone } from '../ui/tones'

const TONE: Record<Invoice['status'], Tone> = { draft: 'muted', sent: 'accent', paid: 'up' }

interface Asking {
  invoice: Invoice
  kind: 'sent' | 'paid'
  on: string
}

interface Props {
  invoices: Invoice[]
  busy: boolean
  /** The draft open in the form, marked in the list. */
  editing?: number
  onEdit: (invoice: Invoice) => void
  onDelete: (invoice: Invoice) => void
  onSent: (invoice: Invoice, on: string) => Promise<boolean>
  onPaid: (invoice: Invoice, on: string) => Promise<boolean>
  /** Files a sent invoice in Paperless again. */
  onFile: (invoice: Invoice) => void
  /** Opens a PDF (the browser's own tab); the tests replace it. */
  open?: (path: string) => void
}

/** Where a sent invoice is in Paperless: filing, a link to its document, or not (the row says why). */
function PaperlessTag({ invoice }: { invoice: Invoice }) {
  if (invoice.paperless === 'filing')
    return (
      <Tag variant="outline" size="micro">
        Filing in Paperless…
      </Tag>
    )
  if (invoice.paperless !== 'filed') return null
  if (!invoice.paperless_link)
    return (
      <Tag variant="outline" size="micro">
        In Paperless
      </Tag>
    )
  return (
    <a href={invoice.paperless_link} target="_blank" rel="noreferrer" className="hit rounded-tag text-label font-medium text-accent-fg hover:underline">
      In Paperless ↗
    </a>
  )
}

const openInBrowser = (path: string) => {
  window.open(path, '_blank', 'noopener')
}

/**
 * Every invoice, newest first: number, quarter, state and total, with the PDF and what its
 * state allows. Mark sent and Mark paid ask first, with the day it happened (today unless
 * changed): sent locks the invoice for good.
 */
export function InvoiceList({ invoices, busy, editing, onEdit, onDelete, onSent, onPaid, onFile, open = openInBrowser }: Props) {
  const [asking, setAsking] = useState<Asking>()

  if (invoices.length === 0) return <p className="text-muted">No invoices yet. The form makes the first one.</p>

  function actions(inv: Invoice): RowAction[] {
    const list: RowAction[] = [
      { label: `Open the PDF of ${inv.number}`, text: 'Open PDF', icon: FileText, onClick: () => open(pdfPath(inv.id)) },
      { label: `Download ${inv.number}`, text: 'Download', icon: FileDown, onClick: () => open(pdfPath(inv.id, true)) },
    ]
    const ask = (kind: Asking['kind']) => () => setAsking({ invoice: inv, kind, on: todayIso() })
    if (inv.status === 'draft') {
      list.push(
        { label: `Change ${inv.number}`, text: 'Change', icon: Pencil, onClick: () => onEdit(inv), disabled: busy },
        { label: `Mark ${inv.number} sent`, text: 'Mark sent', icon: Send, onClick: ask('sent'), disabled: busy },
      )
      if (deletable(inv, invoices))
        list.push({ label: `Delete ${inv.number}`, text: 'Delete', icon: Trash2, onClick: () => onDelete(inv), disabled: busy, danger: true })
    }
    if (inv.status === 'sent') list.push({ label: `Mark ${inv.number} paid`, text: 'Mark paid', icon: BadgeCheck, onClick: ask('paid'), disabled: busy })
    return list
  }

  async function confirm() {
    if (!asking) return
    const done = asking.kind === 'sent' ? await onSent(asking.invoice, asking.on) : await onPaid(asking.invoice, asking.on)
    if (done) setAsking(undefined)
  }

  return (
    <ul className="grid grid-cols-1 gap-1.5">
      {invoices.map((inv) => (
        <li key={inv.id} className={cn('rounded-control bg-raised/60 px-3 py-2', editing === inv.id && 'ring-1 ring-accent-line/50')}>
          <div className="flex items-center gap-3">
            <div className="min-w-0 flex-1">
              <p className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                <span className="font-mono text-title">{inv.number}</span>
                <span className="text-muted">{quarterText(inv.period)}</span>
              </p>
              <p className="mt-0.5 flex flex-wrap items-center gap-1.5">
                <Tag tone={TONE[inv.status]} size="micro">
                  {statusText(inv)}
                </Tag>
                <PaperlessTag invoice={inv} />
              </p>
            </div>
            <span className="shrink-0 text-title tabular-nums">{euro(inv.total_cents)}</span>
            <RowActions name={inv.number} actions={actions(inv)} />
          </div>
          {inv.paperless === 'failed' && (
            <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-small">
              <span className="text-down">Not in Paperless: {inv.paperless_problem}</span>
              <Button size="sm" disabled={busy} onClick={() => onFile(inv)} aria-label={`File ${inv.number} in Paperless`}>
                Try again
              </Button>
            </p>
          )}
          {asking?.invoice.id === inv.id && (
            <div role="group" aria-label={`Mark ${inv.number} ${asking.kind}`} className="mt-2.5 border-t border-line pt-2.5">
              <p className="flex flex-wrap items-center gap-2 text-small">
                <label htmlFor={`invoice-${inv.id}-on`}>{asking.kind === 'sent' ? 'Sent on' : 'Paid on'}</label>
                <input
                  id={`invoice-${inv.id}-on`}
                  type="date"
                  className={inlineInputClass}
                  value={asking.on}
                  onChange={(e) => setAsking({ ...asking, on: e.target.value })}
                />
              </p>
              {asking.kind === 'sent' && (
                <p className="mt-1.5 text-small text-muted">Once sent, {inv.number} is locked; a mistake is put right with a new invoice.</p>
              )}
              <div className="mt-2.5 flex gap-2">
                <Button size="sm" variant="primary" disabled={busy || !asking.on} onClick={confirm}>
                  {asking.kind === 'sent' ? 'Mark sent' : 'Mark paid'}
                </Button>
                <Button size="sm" disabled={busy} onClick={() => setAsking(undefined)}>
                  Cancel
                </Button>
              </div>
            </div>
          )}
        </li>
      ))}
    </ul>
  )
}
