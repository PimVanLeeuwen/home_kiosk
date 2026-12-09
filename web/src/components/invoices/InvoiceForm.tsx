import { Plus, X } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { amountText, euro, MAX_COSTS, parseAmount, type InvoiceDraft } from '../../lib/invoices'
import { Button } from '../ui/Button'
import { iconButtonClass } from '../ui/buttonStyles'
import { inputClass } from '../ui/fieldStyles'
import { Segmented } from '../ui/Segmented'

const label = 'mb-1.5 block text-small font-medium text-muted'

interface Row {
  key: number
  description: string
  amount: string
}

let nextKey = 0
const row = (description = '', cents = 0): Row => ({ key: nextKey++, description, amount: amountText(cents) })

/** Room for a row's remove button where there is none, so the amounts line up. */
const gap = <span aria-hidden="true" className="size-8 shrink-0 pointer-coarse:size-11" />

const QUARTERS: ['1' | '2' | '3' | '4', string][] = [
  ['1', 'Q1'],
  ['2', 'Q2'],
  ['3', 'Q3'],
  ['4', 'Q4'],
]

interface Props {
  /** The draft being changed, or the hub's proposal for a new one. */
  initial: InvoiceDraft
  /** The number of the draft being changed; none for a new one. */
  number?: string
  busy: boolean
  onSave: (draft: InvoiceDraft) => void
  onCancel?: () => void
}

/**
 * A draft invoice: its date and quarter, the costs passed on (up to ten lines) and the fee,
 * with the totals as they are typed. Amounts read as typed: "21,78", "1.234,56" or "21.78".
 */
export function InvoiceForm({ initial, number, busy, onSave, onCancel }: Props) {
  const [issued, setIssued] = useState(initial.issued)
  const [year, setYear] = useState(String(initial.period.year))
  const [quarter, setQuarter] = useState(String(initial.period.quarter) as '1' | '2' | '3' | '4')
  const [costs, setCosts] = useState(() => initial.costs.map((c) => row(c.description, c.cents)))
  const [fee, setFee] = useState(() => row(initial.fee.description, initial.fee.cents))
  const [problem, setProblem] = useState<string>()

  const setCost = (key: number, change: Partial<Row>) => setCosts((rows) => rows.map((r) => (r.key === key ? { ...r, ...change } : r)))
  const costsCents = costs.reduce((sum, r) => sum + (parseAmount(r.amount) ?? 0), 0)
  const feeCents = parseAmount(fee.amount) ?? 0

  function submit(e: FormEvent) {
    e.preventDefault()
    const lines = [...costs, fee]
    if (!issued) return setProblem('Give the invoice a date.')
    if (!/^\d{4}$/.test(year)) return setProblem('The quarter needs a year, like 2027.')
    if (lines.some((r) => !r.description.trim())) return setProblem('Every line needs a description.')
    if (lines.some((r) => parseAmount(r.amount) === null))
      return setProblem('Write each amount in euros, like 21,78.')
    setProblem(undefined)
    onSave({
      issued,
      period: { year: Number(year), quarter: Number(quarter) },
      costs: costs.map((r) => ({ description: r.description.trim(), cents: parseAmount(r.amount)! })),
      fee: { description: fee.description.trim(), cents: parseAmount(fee.amount)! },
    })
  }

  const lineFields = (r: Row, name: string, onChange: (change: Partial<Row>) => void) => (
    <div className="grid min-w-0 flex-1 grid-cols-[minmax(0,1fr)_5.5rem] gap-2 sm:grid-cols-[minmax(0,1fr)_7.5rem]">
      <input
        aria-label={`${name} description`}
        className={inputClass}
        value={r.description}
        maxLength={120}
        placeholder="Hosting, January to March"
        onChange={(e) => onChange({ description: e.target.value })}
      />
      <input
        aria-label={`${name} amount`}
        inputMode="decimal"
        className={`${inputClass} text-right tabular-nums`}
        value={r.amount}
        placeholder="0,00"
        onChange={(e) => onChange({ amount: e.target.value })}
      />
    </div>
  )

  return (
    <form onSubmit={submit} className="grid gap-5" aria-label={number ? `Change invoice ${number}` : 'New invoice'}>
      <div className="flex flex-wrap items-end gap-x-6 gap-y-4">
        <div>
          <label htmlFor="invoice-issued" className={label}>
            Date
          </label>
          <input id="invoice-issued" type="date" className={inputClass} value={issued} onChange={(e) => setIssued(e.target.value)} />
        </div>
        <div>
          <span className={label}>
            Quarter
          </span>
          <div className="flex items-center gap-2">
            <Segmented label="Quarter" options={QUARTERS} value={quarter} onChange={setQuarter} />
            <input
              aria-label="Year"
              inputMode="numeric"
              className={`${inputClass} w-20 tabular-nums`}
              value={year}
              maxLength={4}
              onChange={(e) => setYear(e.target.value)}
            />
          </div>
        </div>
      </div>

      <fieldset className="grid gap-2">
        <legend className={label}>Costs passed on, at cost price</legend>
        {costs.length === 0 && <p className="text-small text-faint">No costs this quarter.</p>}
        {costs.map((r, i) => (
          <div key={r.key} className="flex items-center gap-1">
            {lineFields(r, `Cost ${i + 1}`, (change) => setCost(r.key, change))}
            <button
              type="button"
              aria-label={`Remove cost ${i + 1}`}
              className={iconButtonClass}
              onClick={() => setCosts((rows) => rows.filter((x) => x.key !== r.key))}
            >
              <X aria-hidden="true" className="size-4" />
            </button>
          </div>
        ))}
        {costs.length < MAX_COSTS && (
          <div>
            <Button size="sm" onClick={() => setCosts((rows) => [...rows, row()])}>
              <Plus aria-hidden="true" className="size-3.5" /> Add a cost
            </Button>
          </div>
        )}
      </fieldset>

      <fieldset className="grid gap-2">
        <legend className={label}>Fee</legend>
        <div className="flex items-center gap-1">
          {lineFields(fee, 'Fee', (change) => setFee((f) => ({ ...f, ...change })))}
          {gap}
        </div>
      </fieldset>

      <div className="flex gap-1 border-t border-line pt-3">
        <dl className="grid flex-1 grid-cols-[1fr_auto] gap-x-4 gap-y-1 px-3 tabular-nums">
          <dt className="text-muted">Costs</dt>
          <dd className="text-right text-muted">{euro(costsCents)}</dd>
          <dt className="font-medium">Total</dt>
          <dd className="text-right font-medium" data-testid="invoice-total">
            {euro(costsCents + feeCents)}
          </dd>
        </dl>
        {gap}
      </div>

      {problem && (
        <p role="alert" className="text-small text-down">
          {problem}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" variant="primary" disabled={busy}>
          {number ? 'Save' : 'Save draft'}
        </Button>
        {onCancel && (
          <Button onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  )
}
