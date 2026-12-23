import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import type { Reminders } from '../lib/reminders'
import { renderRoute } from '../test/renderRoute'
import { failWith, sentBody, stubApi } from '../test/stubApi'

const NOW = new Date(2026, 10, 4, 9, 0)
const BINS = {
  id: 1, title: 'Bins out', start: '2026-11-04', at: '07:30', notify: 'evening' as const, next: '2026-11-04',
  repeat: { kind: 'every' as const, every: 2, unit: 'weeks' as const, weekdays: [], day: 1 as const, months: 1 },
}
const DATA: Reminders = {
  as_of: NOW.toISOString(), stale: false, today: '2026-11-04',
  due: [{ id: 1, title: 'Bins out', at: '07:30', done: false }],
  reminders: [BINS],
}

describe('RemindersPage', () => {
  it("shows today's reminders and every reminder with how it repeats", async () => {
    stubApi({ '/api/reminders': DATA })
    renderRoute('/now/reminders')

    expect(await screen.findByText('1 today')).toBeInTheDocument()
    const today = screen.getByRole('region', { name: 'Today' })
    expect(within(today).getByRole('checkbox', { name: 'Bins out done' })).toHaveAttribute('aria-checked', 'false')
    const all = screen.getByRole('region', { name: 'All reminders' })
    expect(all).toHaveTextContent('Today07:30Bins outEvery 2 weeks · Message the evening before')
    // A time is a number, not a technical value: the sans with tabular figures, never mono.
    for (const time of screen.getAllByText('07:30')) expect(time).not.toHaveClass('font-mono')
  })

  it('adds a weekly reminder and ticks one off', async () => {
    const fetchMock = stubApi({
      '/api/reminders': DATA,
      'POST /api/reminders': DATA,
      'POST /api/reminders/1/done': { ...DATA, due: [{ ...DATA.due[0], done: true }] },
    })
    renderRoute('/now/reminders')
    const form = await screen.findByRole('form', { name: 'Add a reminder' })

    fireEvent.change(within(form).getByLabelText('Title'), { target: { value: ' Water the plants ' } })
    fireEvent.click(within(form).getByRole('radio', { name: 'Weekly' }))
    fireEvent.click(within(form).getByRole('button', { name: 'Add reminder' }))
    expect(await within(form).findByRole('alert')).toHaveTextContent('Choose at least one day of the week.')
    fireEvent.click(within(form).getByRole('button', { name: 'Thu' }))
    fireEvent.click(within(form).getByRole('button', { name: 'Mon' }))
    fireEvent.click(within(form).getByRole('button', { name: 'Add reminder' }))

    await waitFor(() => expect(sentBody(fetchMock, 'POST', '/api/reminders')).toMatchObject({
      title: 'Water the plants', at: null, notify: 'at', repeat: { kind: 'weekly', weekdays: [0, 3] },
    }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Bins out done' }))
    await waitFor(() => expect(screen.getByRole('checkbox', { name: 'Bins out done' })).toHaveAttribute('aria-checked', 'true'))
    expect(sentBody(fetchMock, 'POST', '/api/reminders/1/done')).toEqual({ day: '2026-11-04', done: true })
  })

  it('adds a reminder every few months', async () => {
    const fetchMock = stubApi({ '/api/reminders': DATA, 'POST /api/reminders': DATA })
    renderRoute('/now/reminders')

    const form = await screen.findByRole('form', { name: 'Add a reminder' })
    fireEvent.change(within(form).getByLabelText('Title'), { target: { value: 'Send the invoice' } })
    fireEvent.click(within(form).getByRole('radio', { name: 'Monthly' }))
    const months = within(form).getByRole('spinbutton', { name: 'How many months' })
    expect(months).toHaveValue(1)
    expect(within(form).getByText(/month on the/)).toBeInTheDocument()
    fireEvent.change(months, { target: { value: '40' } })
    expect(months).toHaveValue(12)
    fireEvent.change(months, { target: { value: '3' } })
    expect(within(form).getByText(/months on the/)).toBeInTheDocument()
    fireEvent.click(within(form).getByRole('button', { name: 'Add reminder' }))

    await waitFor(() => expect(sentBody(fetchMock, 'POST', '/api/reminders')).toMatchObject({
      title: 'Send the invoice', repeat: { kind: 'monthly', day: 1, months: 3 },
    }))
  })

  it('changes and deletes a reminder, and says why a write failed', async () => {
    const fetchMock = stubApi({
      '/api/reminders': DATA,
      'PUT /api/reminders/1': failWith(422, { detail: 'an hour before needs a time' }),
      'DELETE /api/reminders/1': { ...DATA, due: [], reminders: [] },
    })
    renderRoute('/now/reminders')

    fireEvent.click(await screen.findByRole('button', { name: 'Change Bins out' }))
    const form = screen.getByRole('form', { name: 'Change the reminder' })
    expect(within(form).getByLabelText('Title')).toHaveValue('Bins out')
    expect(within(form).getByLabelText('Title')).toHaveFocus()
    fireEvent.click(within(form).getByRole('button', { name: 'Save changes' }))
    expect(await screen.findByText('an hour before needs a time')).toBeInTheDocument()
    expect(sentBody(fetchMock, 'PUT', '/api/reminders/1')).toMatchObject({ title: 'Bins out', repeat: { every: 2 } })

    fireEvent.click(screen.getByRole('button', { name: 'Delete Bins out' }))
    fireEvent.click(screen.getByRole('button', { name: 'Delete for good' }))
    expect(await screen.findByText(/No reminders yet/)).toBeInTheDocument()
    expect(screen.getByText('Nothing to remember today.')).toBeInTheDocument()
  })

  it('folds finished reminders away, with the day they were', async () => {
    const past = { ...BINS, id: 2, title: 'Buy tickets', start: '2026-10-30', at: null, next: null, repeat: { ...BINS.repeat, kind: 'none' as const } }
    stubApi({ '/api/reminders': { ...DATA, reminders: [BINS, past] } })
    renderRoute('/now/reminders')

    const all = await screen.findByRole('region', { name: 'All reminders' })
    const folded = within(all).getByText('Finished (1)').closest('details')!
    expect(folded).not.toHaveAttribute('open')
    expect(folded).toHaveTextContent('Buy ticketsWas Fri 30 Oct')
    expect(folded).not.toHaveTextContent('Bins out')
    expect(within(all).queryByText('No more')).not.toBeInTheDocument()
  })

  it('puts the list before the form, with Add leading to it', async () => {
    stubApi({ '/api/reminders': DATA })
    renderRoute('/now/reminders')

    const all = await screen.findByRole('region', { name: 'All reminders' })
    const form = screen.getByRole('form', { name: 'Add a reminder' })
    expect(all.compareDocumentPosition(form) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    fireEvent.click(within(all).getByRole('button', { name: 'Add a reminder' }))
    expect(within(form).getByLabelText('Title')).toHaveFocus()
  })

  it('says when the reminders are not available', async () => {
    stubApi({ '/api/reminders': failWith(500, { detail: 'boom' }) })
    renderRoute('/now/reminders')
    expect(await screen.findByText(/Reminders are not available right now/)).toBeInTheDocument()
  })
})
