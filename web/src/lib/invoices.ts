/**
 * Invoices (plan.md M40): one a quarter to one client, the costs passed on at cost price
 * plus a fee. The hub (app/invoices.py) numbers, totals and locks them; this words them and
 * reads the amounts typed in the form.
 */

import { formatPrice } from './format'

export interface Line {
  description: string
  cents: number
}

export interface Period {
  year: number
  quarter: number
}

/** What the form sends, and `/api/invoices/next` proposes. */
export interface InvoiceDraft {
  /** YYYY-MM-DD. */
  issued: string
  period: Period
  costs: Line[]
  fee: Line
}

export type InvoiceStatus = 'draft' | 'sent' | 'paid'

export interface Invoice extends InvoiceDraft {
  id: number
  number: string
  status: InvoiceStatus
  sent_on: string | null
  paid_on: string | null
  costs_cents: number
  total_cents: number
  /** Where a sent invoice's PDF is in Paperless; null for a draft. */
  paperless: 'filing' | 'filed' | 'failed' | null
  paperless_problem: string | null
  /** The document in Paperless, when the hub knows its address. */
  paperless_link: string | null
}

/** `/api/invoices`; adding one also answers it as `made`. */
export interface Invoices {
  as_of: string
  stale: boolean
  /** Settings, Invoices holds enough to send one. */
  ready: boolean
  invoices: Invoice[]
  made?: Invoice
}

/** Settings, Invoices (`/api/settings/invoices`). */
export interface InvoiceSettings {
  sender_name: string
  sender_address: string
  sender_email: string
  iban: string
  client_name: string
  client_address: string
  client_reference: string
  fee_description: string
  fee_cents: number
  term_days: number
  ready?: boolean
}

export const MAX_COSTS = 10

/** "€ 1.234,56". */
export const euro = (cents: number) => formatPrice(cents / 100)

/** What an amount field starts with: "1234,56", "" for nothing. */
export const amountText = (cents: number) => (cents ? (cents / 100).toFixed(2).replace('.', ',') : '')

/**
 * An amount as typed, in cents: "21,78", "1.234,56", "€ 21.78" and "150" all read; null when
 * it is not an amount. A dot with three digits after it is a thousands dot ("1.234").
 */
export function parseAmount(text: string): number | null {
  const t = text.replace(/[€\s]/g, '')
  let value: string | undefined
  if (/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(t) || /^\d+(,\d{1,2})?$/.test(t)) value = t.replace(/\./g, '').replace(',', '.')
  else if (/^\d+\.\d{1,2}$/.test(t)) value = t
  if (value === undefined) return null
  const cents = Math.round(Number(value) * 100)
  return cents <= 10_000_000 ? cents : null
}

/** "Q1 2027". */
export const quarterText = ({ year, quarter }: Period) => `Q${quarter} ${year}`

const day = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })

/** "2 Apr 2027". */
export const dayText = (iso: string) => day.format(new Date(`${iso}T12:00:00`))

/** "Draft", "Sent 2 Apr 2027", "Paid 20 Apr 2027". */
export function statusText(invoice: Pick<Invoice, 'status' | 'sent_on' | 'paid_on'>): string {
  if (invoice.status === 'paid' && invoice.paid_on) return `Paid ${dayText(invoice.paid_on)}`
  if (invoice.status === 'sent' && invoice.sent_on) return `Sent ${dayText(invoice.sent_on)}`
  return 'Draft'
}

/** The page's header word: "1 awaiting payment", "1 draft", "All paid", "None yet". */
export function headerText(invoices: Invoice[]): string {
  const sent = invoices.filter((i) => i.status === 'sent').length
  const drafts = invoices.filter((i) => i.status === 'draft').length
  if (sent) return `${sent} awaiting payment`
  if (drafts) return `${drafts} draft${drafts === 1 ? '' : 's'}`
  return invoices.length ? 'All paid' : 'None yet'
}

/** Only the newest invoice can be deleted, and only while it is a draft. */
export const deletable = (invoice: Invoice, invoices: Invoice[]) =>
  invoice.status === 'draft' && invoices[0]?.id === invoice.id

/** The PDF's address; `download` saves it instead of showing it. */
export const pdfPath = (id: number, download = false) => `/api/invoices/${id}/pdf${download ? '?download=true' : ''}`

/** Today as YYYY-MM-DD, in the browser's zone. */
export function todayIso(now = new Date()): string {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}
