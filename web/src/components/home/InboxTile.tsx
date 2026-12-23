import { itemTitle, type Inbox } from '../../lib/inbox'
import { PATHS } from '../../lib/paths'
import { CalmTile } from './CalmTile'

/** What waits to be filed, on Today while anything does (plan.md M39): how many, and the newest. */
export function InboxTile({ data }: { data: Inbox | undefined }) {
  if (!data) return null
  const newest = data.items[0]
  return (
    <CalmTile
      title="Inbox"
      to={PATHS.inbox}
      what="The inbox"
      figure={data.waiting}
      unit="to file"
      note={newest && <span className="line-clamp-2 break-words">{itemTitle(newest)}</span>}
      stale={data.stale}
    />
  )
}
