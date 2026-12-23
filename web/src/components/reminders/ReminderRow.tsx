import { Pencil, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { cn } from '../../lib/cn'
import { nextText, notifyText, repeatText, type Reminder } from '../../lib/reminders'
import { Button } from '../ui/Button'
import { Surface } from '../ui/Card'
import { RowActions } from '../ui/RowActions'

interface Props {
  reminder: Reminder
  today: string
  busy: boolean
  onEdit: () => void
  onDelete: () => void
}

/** One reminder: its next day beside its whole title, how it repeats, and its actions; Delete asks right under it. */
export function ReminderRow({ reminder: r, today, busy, onEdit, onDelete }: Props) {
  const [asking, setAsking] = useState(false)
  const next = nextText(r.next, today)
  return (
    <li className="py-2.5">
      <div className="flex items-start gap-3">
        {r.next && (
          <div className="w-20 shrink-0 pt-0.5 text-small">
            <span className={cn('block font-medium', next === 'Today' ? 'text-accent-fg' : 'text-fg')}>{next}</span>
            {r.at && <span className="text-faint">{r.at}</span>}
          </div>
        )}
        <div className="min-w-0 flex-1">
          <p className={cn('text-title font-medium break-words', !r.next && 'text-muted')}>{r.title}</p>
          {/* One that has passed: the day it was, as its repeat and message no longer matter. */}
          <p className="text-small text-muted">{r.next ? `${repeatText(r)} · ${notifyText(r)}` : `Was ${nextText(r.start, today)}`}</p>
        </div>
        <RowActions
          name={r.title}
          actions={[
            { label: `Change ${r.title}`, text: 'Change', icon: Pencil, onClick: onEdit },
            { label: `Delete ${r.title}`, text: 'Delete', icon: Trash2, onClick: () => setAsking(true), danger: true },
          ]}
        />
      </div>
      {asking && (
        <Surface padding="compact" look="down" role="alert" className="mt-2 flex flex-wrap items-center gap-3">
          <p className="basis-full sm:flex-1 sm:basis-0">Delete &quot;{r.title}&quot; and every day it falls? There is no undo.</p>
          <Button variant="danger" onClick={onDelete} disabled={busy}>
            <Trash2 aria-hidden="true" className="size-4" />
            Delete for good
          </Button>
          <Button onClick={() => setAsking(false)} disabled={busy}>
            Keep it
          </Button>
        </Surface>
      )}
    </li>
  )
}
