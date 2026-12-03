import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { inboxState } from '../../lib/homeStates'
import type { Inbox, InboxItem } from '../../lib/inbox'
import type { InboxState } from '../../lib/useInbox'
import { InboxCard } from './InboxCard'

const at = '2026-12-03T09:00:00Z'
const items: InboxItem[] = [1, 2, 3, 4].map((id) => ({
  id, note: `Item ${id}`, created: at, files: id === 1 ? [{ n: 1, name: 'a.pdf', type: 'application/pdf', size: 10 }] : [],
}))
const data = (list: InboxItem[]): Inbox => ({ as_of: at, stale: false, waiting: list.length, items: list })
const state = (d: Inbox | undefined): InboxState => ({
  data: d, error: undefined, busy: false, failed: undefined, submit: async () => true, drop: async () => true,
})

describe('InboxCard', () => {
  it('shows only while something waits, never as live', () => {
    expect(inboxState(undefined)).toBe('hidden')
    expect(inboxState(data([]))).toBe('hidden')
    expect(inboxState(data(items))).toBe('quiet')
  })

  it('lists the newest three with their file count and links to the page', () => {
    render(<MemoryRouter><InboxCard inbox={state(data(items))} /></MemoryRouter>)
    const card = screen.getByRole('region', { name: 'Inbox' })
    expect(card).toHaveTextContent('Item 1')
    expect(card).toHaveTextContent('1 file')
    expect(card).toHaveTextContent('Item 3')
    expect(card).not.toHaveTextContent('Item 4')
    expect(card).toHaveTextContent('and 1 more')
    expect(screen.queryByRole('button', { name: /Remove/ })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Open the inbox/ })).toHaveAttribute('href', '/now/inbox')
  })
})
