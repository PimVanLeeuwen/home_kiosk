import { CARD_ITEMS } from '../../lib/inbox'
import { PATHS } from '../../lib/paths'
import type { InboxState } from '../../lib/useInbox'
import { InboxList } from '../inbox/InboxList'
import { Card } from '../ui/Card'
import { StaleNote } from '../ui/states'

/** What waits to be filed, on Home while anything does (plan.md M39): the newest three. */
export function InboxCard({ inbox }: { inbox: InboxState }) {
  const { data } = inbox
  return (
    <Card title="Inbox" link={{ to: PATHS.inbox, label: 'Open the inbox' }}>
      {data && <InboxList items={data.items} limit={CARD_ITEMS} />}
      {data?.stale && <StaleNote />}
    </Card>
  )
}
