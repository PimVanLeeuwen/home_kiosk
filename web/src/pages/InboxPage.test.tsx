import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import type { Inbox, InboxItem } from '../lib/inbox'
import { renderRoute } from '../test/renderRoute'
import { failWith, sentBody, stubApi } from '../test/stubApi'

const NOW = new Date(2026, 11, 3, 9, 0)
const BHV: InboxItem = {
  id: 7, note: 'BHV certificate\nvalid two years', created: NOW.toISOString(),
  files: [{ n: 1, name: 'bhv.pdf', type: 'application/pdf', size: 120_000 }, { n: 2, name: 'back.jpg', type: 'image/jpeg', size: 2_400_000 }],
}
const BIKE: InboxItem = { id: 8, note: 'Frame number WTU123', created: NOW.toISOString(), files: [] }
const DATA: Inbox = { as_of: NOW.toISOString(), stale: false, waiting: 2, items: [BIKE, BHV] }
const later = (data: Partial<Inbox>): Inbox => ({ ...DATA, as_of: new Date(NOW.getTime() + 1000).toISOString(), ...data })
const pdf = (name: string) => new File(['%PDF-1.7'], name, { type: 'application/pdf' })

describe('InboxPage', () => {
  it('lists what waits, with the note, the files and a thumbnail for a picture', async () => {
    stubApi({ '/api/inbox': DATA })
    renderRoute('/now/inbox')

    expect(await screen.findByText('2 waiting')).toBeInTheDocument()
    const waiting = screen.getByRole('region', { name: 'Waiting' })
    expect(waiting).toHaveTextContent('BHV certificate')
    expect(waiting).toHaveTextContent('valid two years')
    const files = within(waiting).getByRole('list', { name: 'Files of BHV certificate' })
    const links = within(files).getAllByRole('link')
    expect(links.map((a) => a.getAttribute('href'))).toEqual(['/api/inbox/7/files/1', '/api/inbox/7/files/2'])
    expect(links[1].querySelector('img')).toHaveAttribute('src', '/api/inbox/7/files/2')
    expect(links[0].querySelector('img')).toBeNull()
  })

  it('says when nothing waits', async () => {
    stubApi({ '/api/inbox': { ...DATA, waiting: 0, items: [] } })
    renderRoute('/now/inbox')
    expect(await screen.findByText('Nothing waiting. Everything is filed.')).toBeInTheDocument()
    expect(screen.getByText('Empty')).toBeInTheDocument()
  })

  it('sends files and a note, then clears the form', async () => {
    const fetchMock = stubApi({ '/api/inbox': DATA, 'POST /api/inbox': later({ waiting: 3, added: 9 }) })
    renderRoute('/now/inbox')
    const form = await screen.findByRole('form', { name: 'Add to the inbox' })

    fireEvent.click(within(form).getByRole('button', { name: 'Add to inbox' }))
    expect(await within(form).findByRole('alert')).toHaveTextContent('Add a file or a note.')

    fireEvent.change(within(form).getByLabelText(/Files/), { target: { files: [pdf('bhv.pdf'), pdf('extra.pdf')] } })
    fireEvent.click(within(form).getByRole('button', { name: 'Leave out extra.pdf' }))
    expect(within(form).getByRole('list', { name: 'Chosen files' })).toHaveTextContent(/^bhv\.pdf/)
    fireEvent.change(within(form).getByLabelText(/Note/), { target: { value: ' BHV certificate ' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Add to inbox' }))

    await waitFor(() => expect(sentBody(fetchMock, 'POST', '/api/inbox')).toEqual({
      note: 'BHV certificate', files: [{ name: 'bhv.pdf', data: btoa('%PDF-1.7') }],
    }))
    await waitFor(() => expect(within(form).getByLabelText(/Note/)).toHaveValue(''))
    expect(within(form).queryByRole('list', { name: 'Chosen files' })).not.toBeInTheDocument()
    expect(await screen.findByText('3 waiting')).toBeInTheDocument()
  })

  it('keeps the form and says why the hub refused it', async () => {
    stubApi({ '/api/inbox': DATA, 'POST /api/inbox': failWith(422, { detail: 'page.html is not a PDF or a photo (JPEG, PNG, WebP, HEIC).' }) })
    renderRoute('/now/inbox')
    const form = await screen.findByRole('form', { name: 'Add to the inbox' })

    fireEvent.change(within(form).getByLabelText(/Note/), { target: { value: 'something' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Add to inbox' }))

    expect(await screen.findByText(/is not a PDF or a photo/)).toBeInTheDocument()
    expect(within(form).getByLabelText(/Note/)).toHaveValue('something')
  })

  it('removes an item only after a second tap', async () => {
    const fetchMock = stubApi({ '/api/inbox': DATA, 'DELETE /api/inbox/8': later({ waiting: 1, items: [BHV] }) })
    renderRoute('/now/inbox')

    fireEvent.click(await screen.findByRole('button', { name: 'Remove Frame number WTU123' }))
    const confirm = screen.getByRole('group', { name: 'Remove for good?' })
    fireEvent.click(within(confirm).getByRole('button', { name: 'Keep' }))
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false)

    fireEvent.click(screen.getByRole('button', { name: 'Remove Frame number WTU123' }))
    fireEvent.click(within(screen.getByRole('group', { name: 'Remove for good?' })).getByRole('button', { name: 'Remove' }))
    await waitFor(() => expect(screen.queryByText('Frame number WTU123')).not.toBeInTheDocument())
    expect(screen.getByText('1 waiting')).toBeInTheDocument()
  })
})
