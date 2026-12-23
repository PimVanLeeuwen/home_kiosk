import { cn } from '../../lib/cn'
import type { DueReminder } from '../../lib/reminders'
import { TickButton } from '../ui/TickButton'

interface Props {
  due: DueReminder[]
  /** Ticks a reminder off for today (or back on). */
  onToggle: (reminder: DueReminder) => void
  busy?: boolean
}

/** Today's reminders, the ones with a time first, as on the Door panel; ticked-off ones struck through. */
export function TodayReminders({ due, onToggle, busy }: Props) {
  if (due.length === 0) return <p className="text-muted">Nothing to remember today.</p>
  return (
    <ul className="grid gap-1.5">
      {due.map((r) => (
        <li key={r.id} className={cn('flex items-center gap-3 rounded-control px-2 py-1.5', !r.done && 'bg-raised/60')}>
          <TickButton name={r.title} done={r.done} disabled={busy} onClick={() => onToggle(r)} />
          <span className={cn('min-w-0 flex-1 text-title break-words', r.done && 'text-faint line-through')}>{r.title}</span>
          <span className={cn('shrink-0 text-small', r.at ? 'text-muted' : 'text-faint')}>{r.at ?? 'All day'}</span>
        </li>
      ))}
    </ul>
  )
}
