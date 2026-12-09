import { useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, sendJson } from '../../lib/api'
import { amountText, parseAmount, type InvoiceSettings as Data } from '../../lib/invoices'
import { useApi } from '../../lib/useApi'
import { Button } from '../ui/Button'
import { Surface } from '../ui/Card'
import { inputClass } from '../ui/fieldStyles'
import { Pill } from '../ui/Pill'
import { Loading, Unavailable } from '../ui/states'

const label = 'mb-1.5 block text-small font-medium text-muted'

function Field({ id, text, optional, children }: { id: string; text: string; optional?: boolean; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={id} className={label}>
        {text} {optional && <span className="font-normal text-faint">(optional)</span>}
      </label>
      {children}
    </div>
  )
}

/**
 * Who sends and who pays, for every invoice (plan.md M40): the sender, the IBAN, the client,
 * and what a first invoice's fee and every invoice's payment term are. A sent invoice keeps
 * the details it went out with, so a change here only reaches drafts and new invoices.
 */
export function InvoiceSettings() {
  const loaded = useApi<Data>('/api/settings/invoices')
  const [saved, setSaved] = useState<Data>()
  const current = saved ?? loaded.data

  if (!current) return loaded.error ? <Unavailable what="Invoice settings" plural /> : <Loading />
  // Saving gives the form the hub's answer (an IBAN in capitals, addresses tidied).
  return <SettingsForm key={JSON.stringify(current)} initial={current} justSaved={!!saved} onSaved={setSaved} />
}

interface FormProps {
  initial: Data
  /** The form was just saved: say so until something changes. */
  justSaved: boolean
  onSaved: (data: Data) => void
}

function SettingsForm({ initial, justSaved, onSaved }: FormProps) {
  const [form, setForm] = useState(initial)
  const [fee, setFee] = useState(amountText(initial.fee_cents))
  const [term, setTerm] = useState(String(initial.term_days))
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string>()
  const [changed, setChanged] = useState(false)
  const set = (change: Partial<Data>) => {
    setChanged(true)
    setForm((f) => ({ ...f, ...change }))
  }
  const text = (key: keyof Data, max = 120) => ({
    id: `invoice-${key}`,
    className: inputClass,
    maxLength: max,
    value: String(form[key] ?? ''),
    onChange: (e: { target: { value: string } }) => set({ [key]: e.target.value }),
  })

  async function submit(e: FormEvent) {
    e.preventDefault()
    const feeCents = fee.trim() ? parseAmount(fee) : 0
    if (feeCents === null) return setProblem('Write the fee in euros, like 150,00.')
    if (!/^\d+$/.test(term) || Number(term) < 1 || Number(term) > 90) return setProblem('The payment term is 1 to 90 days.')
    setProblem(undefined)
    setBusy(true)
    try {
      const body: Data = { ...form, fee_cents: feeCents, term_days: Number(term) }
      delete body.ready
      onSaved(await sendJson<Data>('PUT', '/api/settings/invoices', body))
    } catch (err) {
      setProblem(err instanceof ApiError ? err.message : 'The hub API is not answering.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Surface>
      <form onSubmit={submit} aria-label="Invoice settings" className="grid gap-6">
        <p className="flex flex-wrap items-center gap-2.5 text-small text-faint">
          <Pill tone={initial.ready ? 'up' : 'warn'}>{initial.ready ? 'Ready to send' : 'Not ready'}</Pill>
          On every invoice. A sent invoice keeps the details it went out with.
        </p>
        <fieldset className="grid gap-4 sm:grid-cols-2">
          <legend className="mb-3 text-title font-medium">You</legend>
          <Field id="invoice-sender_name" text="Name">
            <input {...text('sender_name')} autoComplete="off" />
          </Field>
          <Field id="invoice-sender_email" text="Email" optional>
            <input {...text('sender_email')} type="email" autoComplete="off" />
          </Field>
          <Field id="invoice-sender_address" text="Address">
            <textarea {...text('sender_address', 330)} rows={3} />
          </Field>
          <Field id="invoice-iban" text="IBAN">
            <input {...text('iban', 42)} className={`${inputClass} font-mono`} autoComplete="off" spellCheck={false} />
          </Field>
        </fieldset>
        <fieldset className="grid gap-4 sm:grid-cols-2">
          <legend className="mb-3 text-title font-medium">Client</legend>
          <Field id="invoice-client_name" text="Name">
            <input {...text('client_name')} autoComplete="off" />
          </Field>
          <Field id="invoice-client_reference" text="Reference" optional>
            <input {...text('client_reference')} placeholder="t.a.v. de penningmeester" autoComplete="off" />
          </Field>
          <Field id="invoice-client_address" text="Address">
            <textarea {...text('client_address', 330)} rows={3} />
          </Field>
        </fieldset>
        <fieldset className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_9rem_7rem]">
          <legend className="mb-3 text-title font-medium">Fee and payment</legend>
          <Field id="invoice-fee_description" text="Fee description">
            <input {...text('fee_description')} />
          </Field>
          <Field id="invoice-fee" text="Fee">
            <input
              id="invoice-fee"
              inputMode="decimal"
              className={`${inputClass} text-right tabular-nums`}
              value={fee}
              placeholder="0,00"
              onChange={(e) => {
                setChanged(true)
                setFee(e.target.value)
              }}
            />
          </Field>
          <Field id="invoice-term" text="Term (days)">
            <input
              id="invoice-term"
              inputMode="numeric"
              className={`${inputClass} tabular-nums`}
              value={term}
              maxLength={2}
              onChange={(e) => {
                setChanged(true)
                setTerm(e.target.value)
              }}
            />
          </Field>
        </fieldset>
        {problem && (
          <p role="alert" className="text-small text-down">
            {problem}
          </p>
        )}
        <div className="flex items-center gap-3">
          <Button type="submit" variant="primary" disabled={busy}>
            Save
          </Button>
          {justSaved && !changed && (
            <span role="status" className="text-small text-muted">
              Saved.
            </span>
          )}
        </div>
      </form>
    </Surface>
  )
}
