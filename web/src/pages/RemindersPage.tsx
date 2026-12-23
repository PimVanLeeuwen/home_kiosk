import { ChevronDown } from 'lucide-react'
import { useState } from 'react'
import { PageHeader } from '../components/PageHeader'
import { ReminderForm } from '../components/reminders/ReminderForm'
import { ReminderRow } from '../components/reminders/ReminderRow'
import { TodayReminders } from '../components/reminders/TodayReminders'
import { Card } from '../components/ui/Card'
import { JumpToForm } from '../components/ui/JumpToForm'
import { Pill } from '../components/ui/Pill'
import { Loading, StaleNote, Unavailable } from '../components/ui/states'
import { ApiError, sendJson } from '../lib/api'
import { cn } from '../lib/cn'
import {
  isoDay,
  NO_REPEAT,
  type DueReminder,
  type Reminder,
  type ReminderDraft,
  type Reminders,
} from '../lib/reminders'
import { useApi } from '../lib/useApi'

const blank = (): ReminderDraft => ({ title: '', start: isoDay(new Date()), at: null, repeat: NO_REPEAT, notify: 'at' })

const draftOf = ({ title, start, at, repeat, notify }: Reminder): ReminderDraft => ({ title, start, at, repeat, notify })

const LIST = 'grid grid-cols-1 divide-y divide-line-soft'

/** Reminders (plan.md M32): set what to remember on a day, see today's, tick them off. */
export function RemindersPage() {
  const loaded = useApi<Reminders>('/api/reminders', 60_000)
  const [fresh, setFresh] = useState<Reminders>()
  const [editing, setEditing] = useState<Reminder>()
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState<string>()
  const [formKey, setFormKey] = useState(0)
  // A write answers with the whole list; keep it until the next poll is newer.
  const data = fresh && (!loaded.data || fresh.as_of >= loaded.data.as_of) ? fresh : loaded.data

  async function write(method: 'POST' | 'PUT' | 'DELETE', path: string, body?: unknown): Promise<boolean> {
    setBusy(true)
    setFailed(undefined)
    try {
      setFresh(await sendJson<Reminders>(method, path, body))
      return true
    } catch (e) {
      setFailed(e instanceof ApiError ? e.message : 'The hub API is not answering.')
      return false
    } finally {
      setBusy(false)
    }
  }

  async function save(draft: ReminderDraft) {
    const ok = editing ? await write('PUT', `/api/reminders/${editing.id}`, draft) : await write('POST', '/api/reminders', draft)
    if (ok) {
      setEditing(undefined)
      setFormKey((k) => k + 1)
    }
  }

  const toggle = (r: DueReminder) => data && write('POST', `/api/reminders/${r.id}/done`, { day: data.today, done: !r.done })

  async function remove(r: Reminder) {
    if (await write('DELETE', `/api/reminders/${r.id}`)) {
      if (editing?.id === r.id) setEditing(undefined)
    }
  }

  const coming = data?.reminders.filter((r) => r.next) ?? []
  const finished = data?.reminders.filter((r) => !r.next) ?? []
  const row = (r: Reminder) => (
    <ReminderRow key={r.id} reminder={r} today={data!.today} busy={busy} onEdit={() => setEditing(r)} onDelete={() => remove(r)} />
  )

  const open = data?.due.filter((r) => !r.done).length ?? 0

  return (
    <>
      <PageHeader
        title="Reminders"
        subtitle="What to remember on a day, on the Door panel and as an ntfy message"
        status={data && <Pill tone={open ? 'accent' : 'muted'}>{open ? `${open} today` : 'Nothing today'}</Pill>}
      />
      {failed && (
        <p role="alert" className="mb-4 text-small text-down">
          {failed}
        </p>
      )}
      {!data && (loaded.error ? <Unavailable what="Reminders" plural /> : <Loading what="reminders" />)}
      {data && (
        <div className="grid gap-5 items-start lg:grid-cols-[1fr_1.15fr] lg:grid-rows-[auto_1fr]">
          {/* On a phone: today, every reminder, then the form; on a wide screen the form is under today. */}
          <Card title="Today" className="lg:col-start-1">
            <TodayReminders due={data.due} onToggle={toggle} busy={busy} />
          </Card>
          <Card
            title="All reminders"
            actions={<JumpToForm field="reminder-title" label="Add a reminder" />}
            className="lg:col-start-2 lg:row-span-2 lg:row-start-1"
          >
            {data.reminders.length === 0 && <p className="text-muted">No reminders yet. Add the first one with the form.</p>}
            {data.reminders.length > 0 && coming.length === 0 && <p className="text-muted">Nothing coming up.</p>}
            {coming.length > 0 && <ul className={LIST}>{coming.map(row)}</ul>}
            {finished.length > 0 && (
              <details className="group mt-3 border-t border-line-soft pt-3">
                <summary className="hit inline-flex cursor-pointer list-none items-center gap-1 text-small font-medium text-muted hover:text-fg [&::-webkit-details-marker]:hidden">
                  Finished ({finished.length})
                  <ChevronDown aria-hidden="true" className="size-4 transition-transform group-open:rotate-180 motion-reduce:transition-none" />
                </summary>
                <ul className={cn(LIST, 'mt-1')}>{finished.map(row)}</ul>
              </details>
            )}
          </Card>
          <Card title={editing ? 'Change the reminder' : 'Add a reminder'} className="lg:col-start-1">
            <ReminderForm
              key={editing ? `edit-${editing.id}` : `new-${formKey}`}
              initial={editing ? draftOf(editing) : blank()}
              editing={!!editing}
              busy={busy}
              onSave={save}
              onCancel={editing ? () => setEditing(undefined) : undefined}
            />
          </Card>
        </div>
      )}
      {data?.stale && <StaleNote />}
    </>
  )
}
