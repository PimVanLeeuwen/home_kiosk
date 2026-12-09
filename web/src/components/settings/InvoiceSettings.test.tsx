import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { InvoiceSettings as Data } from '../../lib/invoices'
import { failWith, sentBody, stubApi } from '../../test/stubApi'
import { InvoiceSettings } from './InvoiceSettings'

const BLANK: Data = {
  sender_name: '', sender_address: '', sender_email: '', iban: '', client_name: '', client_address: '',
  client_reference: '', fee_description: 'Beheer, onderhoud en kleine inhoudelijke wijzigingen', fee_cents: 0,
  term_days: 30, ready: false,
}
const FILLED: Data = { ...BLANK, sender_name: 'Sender', iban: 'NL91ABNA0417164300', client_name: 'Client', fee_cents: 15000, ready: true }

describe('InvoiceSettings', () => {
  it('fills in who sends and who pays, and says when it is ready', async () => {
    const fetchMock = stubApi({ '/api/settings/invoices': BLANK, 'PUT /api/settings/invoices': FILLED })
    render(<InvoiceSettings />)
    const form = await screen.findByRole('form', { name: 'Invoice settings' })
    expect(within(form).getByText('Not ready')).toBeInTheDocument()

    const you = within(within(form).getByRole('group', { name: 'You' }))
    fireEvent.change(you.getByLabelText('Name'), { target: { value: 'Sender' } })
    fireEvent.change(you.getByLabelText('IBAN'), { target: { value: 'nl91 abna 0417 1643 00' } })
    fireEvent.change(within(within(form).getByRole('group', { name: 'Client' })).getByLabelText('Name'), { target: { value: 'Client' } })
    fireEvent.change(within(form).getByLabelText('Fee'), { target: { value: '150,00' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(sentBody(fetchMock, 'PUT', '/api/settings/invoices')).toEqual({
      ...BLANK, ready: undefined, sender_name: 'Sender', iban: 'nl91 abna 0417 1643 00', client_name: 'Client', fee_cents: 15000,
    }))
    expect(await screen.findByText('Ready to send')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Saved.')
    expect(screen.getByLabelText('IBAN')).toHaveValue('NL91ABNA0417164300') // as the hub tidied it
  })

  it('checks the fee and term, and shows the hub\'s reason for the rest', async () => {
    stubApi({ '/api/settings/invoices': BLANK, 'PUT /api/settings/invoices': failWith(422, { detail: [{ loc: ['body', 'iban'], msg: 'Value error, must be a valid IBAN' }] }) })
    render(<InvoiceSettings />)
    const form = await screen.findByRole('form', { name: 'Invoice settings' })

    fireEvent.change(within(form).getByLabelText('Fee'), { target: { value: 'lots' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    expect(await within(form).findByRole('alert')).toHaveTextContent('Write the fee in euros')
    fireEvent.change(within(form).getByLabelText('Fee'), { target: { value: '' } })
    fireEvent.change(within(form).getByLabelText('Term (days)'), { target: { value: '0' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    expect(await within(form).findByRole('alert')).toHaveTextContent('1 to 90 days')
    fireEvent.change(within(form).getByLabelText('Term (days)'), { target: { value: '14' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    expect(await within(form).findByRole('alert')).toHaveTextContent('iban: must be a valid IBAN')
  })
})
