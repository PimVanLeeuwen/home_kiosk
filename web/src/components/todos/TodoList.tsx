import { Pencil } from 'lucide-react'
import { cn } from '../../lib/cn'
import { dueText, type Todo } from '../../lib/todos'
import { iconButtonClass } from '../ui/buttonStyles'
import { Tag } from '../ui/Tag'
import { TickButton } from '../ui/TickButton'

interface Props {
  todos: Todo[]
  today: string
  /** Ticks a todo off (removes it). */
  onTick: (todo: Todo) => void
  onEdit?: (todo: Todo) => void
  /** Show each todo's note under its title. */
  notes?: boolean
  busy?: boolean
}

/** Open todos in the hub's order: High first, then by due date; overdue in red, today in violet. */
export function TodoList({ todos, today, onTick, onEdit, notes, busy }: Props) {
  if (todos.length === 0) return <p className="text-muted">Nothing to do. Enjoy it.</p>
  return (
    <ul className="grid grid-cols-1 gap-1.5">
      {todos.map((t) => (
        <li key={t.id} className="flex items-start gap-3 rounded-control bg-raised/60 px-2 py-1.5">
          <TickButton name={t.title} disabled={busy} onClick={() => onTick(t)} className="mt-0.5" />
          <div className="min-w-0 flex-1 py-0.5">
            {/* The day sits at the right, or under a title that needs the whole row. */}
            <div className="flex flex-wrap items-baseline justify-between gap-x-3">
              <p className="min-w-0 break-words">
                <span className="text-title">{t.title}</span>
                {t.high && (
                  <Tag tone="warn" size="micro" caps className="ml-2 align-[2px]">
                    High
                  </Tag>
                )}
              </p>
              {t.due && (
                <span
                  className={cn(
                    'shrink-0 text-small',
                    t.state === 'overdue' ? 'font-medium text-down' : t.state === 'today' ? 'font-medium text-accent-fg' : 'text-muted',
                  )}
                >
                  {dueText(t.due, today)}
                </span>
              )}
            </div>
            {notes && t.note && <p className="text-small whitespace-pre-line text-muted">{t.note}</p>}
          </div>
          {onEdit && (
            <button type="button" aria-label={`Change ${t.title}`} className={iconButtonClass} onClick={() => onEdit(t)}>
              <Pencil aria-hidden="true" className="size-4" />
            </button>
          )}
        </li>
      ))}
    </ul>
  )
}
