import { InboxForm } from '../components/inbox/InboxForm'
import { InboxList } from '../components/inbox/InboxList'
import { PageHeader } from '../components/PageHeader'
import { Card } from '../components/ui/Card'
import { Pill } from '../components/ui/Pill'
import { Loading, StaleNote, Unavailable } from '../components/ui/states'
import { waitingText } from '../lib/inbox'
import { useInbox } from '../lib/useInbox'

/** Inbox (plan.md M39): drop anything worth keeping; Claude files it into Paperless and Obsidian. */
export function InboxPage() {
  const inbox = useInbox()
  const { data } = inbox

  return (
    <>
      <PageHeader
        title="Inbox"
        subtitle="Drop anything worth keeping; Claude files it into Paperless and Obsidian"
        status={data && <Pill tone={data.waiting ? 'accent' : 'muted'}>{waitingText(data.waiting)}</Pill>}
      />
      {inbox.failed && (
        <p role="alert" className="mb-4 text-small text-down">
          {inbox.failed}
        </p>
      )}
      <div className="grid gap-5 lg:grid-cols-[1fr_1.15fr]">
        <Card title="Add" className="content-start">
          <InboxForm busy={inbox.busy} onSubmit={inbox.submit} />
        </Card>
        <Card title="Waiting">
          {!data && (inbox.error ? <Unavailable what="The inbox" /> : <Loading what="the inbox" />)}
          {data && <InboxList items={data.items} onDrop={inbox.drop} busy={inbox.busy} />}
          {data?.stale && <StaleNote />}
        </Card>
      </div>
    </>
  )
}
