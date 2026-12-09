import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import type { Invoice, InvoiceDraft, Invoices } from '../lib/invoices'
import { renderRoute } from '../test/renderRoute'
import { failWith, sentBody, stubApi } from '../test/stubApi'

const NOW = new Date(2027, 3, 1, 9, 0)
const Q1: Invoice = {
  id: 1, number: '2027-01', issued: '2027-04-01', period: { year: 2027, quarter: 1 },
  costs: [{ description: 'Hosting', cents: 2178 }, { description: 'Domein', cents: 1149 }],
  fee: { description: 'Beheer', cents: 15000 }, status: 'draft', sent_on: null, paid_on: null,
  costs_cents: 3327, total_cents: 18327, paperless: null, paperless_problem: null, paperless_link: null,
}
const Q4: Invoice = { ...Q1, id: 0, number: '2026-04', issued: '2027-01-02', period: { year: 2026, quarter: 4 }, status: 'sent', sent_on: '2027-01-03', paperless: 'filed', paperless_link: 'https://paperless.example/documents/42/details' }
const DATA: Invoices = { as_of: NOW.toISOString(), stale: false, ready: true, invoices: [Q1, Q4] }
const NEXT: InvoiceDraft = { issued: '2027-04-01', period: { year: 2027, quarter: 2 }, costs: [{ description: 'Hosting', cents: 2178 }], fee: { description: 'Beheer', cents: 15000 } }
const later = (data: Partial<Invoices>): Invoices => ({ ...DATA, as_of: new Date(NOW.getTime() + 1000).toISOString(), ...data })

describe('InvoicesPage', () => {
  it('lists the invoices with their quarter, state and total', async () => {
    stubApi({ '/api/invoices': DATA, '/api/invoices/next': NEXT })
    renderRoute('/money/invoices')

    expect(await screen.findByText('1 awaiting payment')).toBeInTheDocument()
    const list = screen.getByRole('region', { name: 'Invoices' })
    const rows = within(list).getAllByRole('listitem')
    expect(rows[0]).toHaveTextContent('2027-01Q1 2027Draft€ 183,27')
    expect(rows[1]).toHaveTextContent('2026-04Q4 2026Sent 3 Jan 2027')
    // A draft can change, be sent and (the newest) deleted; a sent one only gets paid.
    expect(within(rows[0]).getByRole('button', { name: 'Delete 2027-01' })).toBeInTheDocument()
    expect(within(rows[1]).queryByRole('button', { name: /Change|Delete|sent$/ })).toBeNull()
    expect(within(rows[1]).getByRole('button', { name: 'Mark 2026-04 paid' })).toBeInTheDocument()
  })

  it('starts a new invoice from the proposal and saves it with the typed amounts', async () => {
    const fetchMock = stubApi({ '/api/invoices': DATA, '/api/invoices/next': NEXT, 'POST /api/invoices': later({}) })
    renderRoute('/money/invoices')
    const form = await screen.findByRole('form', { name: 'New invoice' })

    expect(within(form).getByLabelText('Cost 1 amount')).toHaveValue('21,78')
    expect(within(form).getByRole('radio', { name: 'Q2' })).toHaveAttribute('aria-checked', 'true')
    fireEvent.click(within(form).getByRole('button', { name: /Add a cost/ }))
    fireEvent.change(within(form).getByLabelText('Cost 2 description'), { target: { value: ' Domeinnaam 2027 ' } })
    fireEvent.change(within(form).getByLabelText('Cost 2 amount'), { target: { value: '11.49' } })
    expect(within(form).getByTestId('invoice-total')).toHaveTextContent('€ 183,27')

    fireEvent.click(within(form).getByRole('button', { name: 'Save draft' }))
    await waitFor(() => expect(sentBody(fetchMock, 'POST', '/api/invoices')).toEqual({
      issued: '2027-04-01', period: { year: 2027, quarter: 2 },
      costs: [{ description: 'Hosting', cents: 2178 }, { description: 'Domeinnaam 2027', cents: 1149 }],
      fee: { description: 'Beheer', cents: 15000 },
    }))
  })

  it('says what is wrong in the form before sending it', async () => {
    const fetchMock = stubApi({ '/api/invoices': DATA, '/api/invoices/next': NEXT })
    renderRoute('/money/invoices')
    const form = await screen.findByRole('form', { name: 'New invoice' })

    fireEvent.change(within(form).getByLabelText('Cost 1 amount'), { target: { value: 'twenty' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save draft' }))
    expect(await within(form).findByRole('alert')).toHaveTextContent('Write each amount in euros, like 21,78.')
    fireEvent.click(within(form).getByRole('button', { name: 'Remove cost 1' }))
    fireEvent.change(within(form).getByLabelText('Fee description'), { target: { value: ' ' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save draft' }))
    expect(await within(form).findByRole('alert')).toHaveTextContent('Every line needs a description.')
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
  })

  it('changes a draft in the form', async () => {
    const fetchMock = stubApi({ '/api/invoices': DATA, '/api/invoices/next': NEXT, 'PUT /api/invoices/1': later({}) })
    renderRoute('/money/invoices')

    fireEvent.click(await screen.findByRole('button', { name: 'Change 2027-01' }))
    const form = screen.getByRole('form', { name: 'Change invoice 2027-01' })
    fireEvent.change(within(form).getByLabelText('Fee amount'), { target: { value: '175' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(sentBody(fetchMock, 'PUT', '/api/invoices/1')).toMatchObject({ fee: { description: 'Beheer', cents: 17500 } }))
    expect(await screen.findByRole('form', { name: 'New invoice' })).toBeInTheDocument()
  })

  it('asks before marking sent, with the day, and shows the hub\'s reason when it refuses', async () => {
    const fetchMock = stubApi({
      '/api/invoices': DATA,
      '/api/invoices/next': NEXT,
      'POST /api/invoices/1/sent': failWith(409, { detail: "Fill in your name, IBAN and the client's name in Settings, Invoices first." }),
    })
    renderRoute('/money/invoices')

    fireEvent.click(await screen.findByRole('button', { name: 'Mark 2027-01 sent' }))
    const ask = screen.getByRole('group', { name: 'Mark 2027-01 sent' })
    expect(ask).toHaveTextContent('Once sent, 2027-01 is locked')
    fireEvent.change(within(ask).getByLabelText('Sent on'), { target: { value: '2027-04-02' } })
    fireEvent.click(within(ask).getByRole('button', { name: 'Mark sent' }))

    await waitFor(() => expect(sentBody(fetchMock, 'POST', '/api/invoices/1/sent')).toEqual({ on: '2027-04-02' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Settings, Invoices first')
    expect(screen.getByRole('group', { name: 'Mark 2027-01 sent' })).toBeInTheDocument() // still asking
  })

  it('marks a sent invoice paid', async () => {
    const paid = later({ invoices: [Q1, { ...Q4, status: 'paid', paid_on: '2027-01-20' }] })
    const fetchMock = stubApi({ '/api/invoices': DATA, '/api/invoices/next': NEXT, 'POST /api/invoices/0/paid': paid })
    renderRoute('/money/invoices')

    fireEvent.click(await screen.findByRole('button', { name: 'Mark 2026-04 paid' }))
    const ask = screen.getByRole('group', { name: 'Mark 2026-04 paid' })
    fireEvent.change(within(ask).getByLabelText('Paid on'), { target: { value: '2027-01-20' } })
    fireEvent.click(within(ask).getByRole('button', { name: 'Mark paid' }))
    await waitFor(() => expect(sentBody(fetchMock, 'POST', '/api/invoices/0/paid')).toEqual({ on: '2027-01-20' }))
    expect(await screen.findByText('Paid 20 Jan 2027')).toBeInTheDocument()
    expect(screen.queryByRole('group', { name: /^Mark/ })).toBeNull()
  })

  it('opens and downloads the PDF', async () => {
    stubApi({ '/api/invoices': DATA, '/api/invoices/next': NEXT })
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    renderRoute('/money/invoices')

    fireEvent.click(await screen.findByRole('button', { name: 'Open the PDF of 2027-01' }))
    fireEvent.click(screen.getByRole('button', { name: 'Download 2027-01' }))
    expect(open.mock.calls.map(([url]) => url)).toEqual(['/api/invoices/1/pdf', '/api/invoices/1/pdf?download=true'])
    open.mockRestore()
  })

  it('points to Settings while the details are missing, and copes without invoices', async () => {
    stubApi({ '/api/invoices': { ...DATA, ready: false, invoices: [] }, '/api/invoices/next': NEXT })
    renderRoute('/money/invoices')

    expect(await screen.findByText('None yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Settings, Invoices' })).toHaveAttribute('href', '/settings/invoices')
    expect(screen.getByText(/No invoices yet/)).toBeInTheDocument()
  })

  it('shows where a sent invoice is in Paperless, and tries a failed one again', async () => {
    const failed: Invoice = { ...Q4, id: 5, number: '2026-03', paperless: 'failed', paperless_link: null, paperless_problem: 'Paperless did not answer (ConnectError).' }
    const filing: Invoice = { ...Q4, id: 6, number: '2026-02', paperless: 'filing', paperless_link: null }
    const fetchMock = stubApi({
      '/api/invoices': { ...DATA, invoices: [Q1, Q4, failed, filing] },
      '/api/invoices/next': NEXT,
      'POST /api/invoices/5/file': later({ invoices: [Q1, Q4, { ...failed, paperless: 'filed', paperless_problem: null }, filing] }),
    })
    renderRoute('/money/invoices')

    const rows = within(await screen.findByRole('region', { name: 'Invoices' })).getAllByRole('listitem')
    expect(within(rows[0]).queryByText(/Paperless/)).toBeNull() // a draft is not filed
    expect(within(rows[1]).getByRole('link', { name: 'In Paperless ↗' })).toHaveAttribute('href', 'https://paperless.example/documents/42/details')
    expect(rows[2]).toHaveTextContent('Not in Paperless: Paperless did not answer (ConnectError).')
    expect(rows[3]).toHaveTextContent('Filing in Paperless…')

    fireEvent.click(within(rows[2]).getByRole('button', { name: 'File 2026-03 in Paperless' }))
    await waitFor(() => expect(fetchMock.mock.calls.some(([url, init]) => url === '/api/invoices/5/file' && init?.method === 'POST')).toBe(true))
    expect(await within(rows[2]).findByText('In Paperless')).toBeInTheDocument()
  })

  it('asks again soon while an invoice is being filed', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const filing: Invoice = { ...Q4, paperless: 'filing', paperless_link: null }
    const fetchMock = stubApi({ '/api/invoices': { ...DATA, invoices: [Q1, filing] }, '/api/invoices/next': NEXT })
    renderRoute('/money/invoices')
    await screen.findByText('Filing in Paperless…')
    const asked = () => fetchMock.mock.calls.filter(([url]) => url === '/api/invoices').length
    const before = asked()
    await act(() => vi.advanceTimersByTimeAsync(10_500))
    expect(asked()).toBe(before + 1)
    vi.useRealTimers()
  })

  it('says so when the hub does not answer', async () => {
    stubApi({})
    renderRoute('/money/invoices')
    expect(await screen.findByText('Invoices are not available right now.')).toBeInTheDocument()
  })
})
