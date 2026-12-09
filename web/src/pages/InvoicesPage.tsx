import { useState } from 'react'
import { Link } from 'react-router'
import { InvoiceForm } from '../components/invoices/InvoiceForm'
import { InvoiceList } from '../components/invoices/InvoiceList'
import { PageHeader } from '../components/PageHeader'
import { Card, Surface } from '../components/ui/Card'
import { Pill } from '../components/ui/Pill'
import { Loading, StaleNote, Unavailable } from '../components/ui/states'
import { headerText, type Invoice, type InvoiceDraft } from '../lib/invoices'
import { useApi } from '../lib/useApi'
import { useInvoices } from '../lib/useInvoices'

const draftOf = ({ issued, period, costs, fee }: Invoice): InvoiceDraft => ({ issued, period, costs, fee })

/** Invoices (plan.md M40): one a quarter, costs at cost price plus a fee, as a PDF. */
export function InvoicesPage() {
  const invoices = useInvoices()
  const proposal = useApi<InvoiceDraft>('/api/invoices/next')
  const { data } = invoices
  const [editing, setEditing] = useState<Invoice>()

  async function save(draft: InvoiceDraft) {
    const ok = editing ? await invoices.change(editing.id, draft) : await invoices.add(draft)
    if (!ok) return
    setEditing(undefined)
    proposal.reload()
  }

  async function remove(inv: Invoice) {
    if (!(await invoices.remove(inv.id))) return
    if (editing?.id === inv.id) setEditing(undefined)
    proposal.reload()
  }

  const sent = data?.invoices.some((i) => i.status === 'sent')

  return (
    <>
      <PageHeader
        title="Invoices"
        subtitle="One a quarter: the costs passed on at cost price, plus your fee"
        status={data && <Pill tone={sent ? 'accent' : data.invoices.length ? 'up' : 'muted'}>{headerText(data.invoices)}</Pill>}
      />
      {invoices.failed && (
        <p role="alert" className="mb-4 text-small text-down">
          {invoices.failed}
        </p>
      )}
      {data && !data.ready && (
        <Surface look="warn" padding="compact" className="mb-5">
          <p>
            Fill in your name, IBAN and the client in{' '}
            <Link to="/settings/invoices" className="hit font-medium text-accent-fg hover:underline">
              Settings, Invoices
            </Link>{' '}
            before a PDF can be made or an invoice sent.
          </p>
        </Surface>
      )}
      {!data && (invoices.error ? <Unavailable what="Invoices" plural /> : <Loading what="invoices" />)}
      {data && (
        <div className="grid gap-5 lg:grid-cols-[1fr_1.1fr]">
          <Card title="Invoices" className="content-start">
            <InvoiceList
              invoices={data.invoices}
              busy={invoices.busy}
              editing={editing?.id}
              onEdit={setEditing}
              onDelete={remove}
              onSent={(inv, on) => invoices.markSent(inv.id, on)}
              onPaid={(inv, on) => invoices.markPaid(inv.id, on)}
              onFile={(inv) => invoices.file(inv.id)}
            />
          </Card>
          <Card title={editing ? `Change ${editing.number}` : 'New invoice'} note={editing ? undefined : 'Starts from the last one'} className="content-start">
            {editing ? (
              <InvoiceForm
                key={`edit-${editing.id}`}
                initial={draftOf(editing)}
                number={editing.number}
                busy={invoices.busy}
                onSave={save}
                onCancel={() => setEditing(undefined)}
              />
            ) : proposal.data ? (
              <InvoiceForm key={JSON.stringify(proposal.data)} initial={proposal.data} busy={invoices.busy} onSave={save} />
            ) : proposal.error ? (
              <Unavailable what="A new invoice" />
            ) : (
              <Loading />
            )}
          </Card>
        </div>
      )}
      {data?.stale && <StaleNote />}
    </>
  )
}
