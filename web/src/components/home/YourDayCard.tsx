import type { CSSProperties, ReactNode } from 'react'
import { Link } from 'react-router'
import type { ApiState } from '../../lib/useApi'
import { cn } from '../../lib/cn'
import { formatTime } from '../../lib/format'
import { PATHS } from '../../lib/paths'
import type { Focus } from '../../lib/today'
import { dueText } from '../../lib/todos'
import { localDate } from '../../lib/train'
import type { Birthdays, Today } from '../../lib/types'
import type { RemindersState } from '../../lib/useReminders'
import type { TodosState } from '../../lib/useTodos'
import { birthdayText, dayPlan, shortDay, type DayPlan, type DayRow } from '../../lib/yourDay'
import { UndoBar } from '../todos/UndoBar'
import { Card } from '../ui/Card'
import { GlowDot } from '../ui/GlowDot'
import { Loading, StaleNote } from '../ui/states'
import { Tag } from '../ui/Tag'
import { TickButton } from '../ui/TickButton'
import { DayRibbon } from './DayRibbon'
import { MinutesRing } from './MinutesRing'

interface Props {
  calendar: Pick<ApiState<Today>, 'data' | 'error'>
  reminders: RemindersState
  todos: TodosState
  birthdays: Pick<ApiState<Birthdays>, 'data' | 'error'>
  now: Date
}

/** The event under way, or the next one within the hour: large, with a countdown in its calendar's colour. */
function FocusEvent({ focus: { event, now, minutes } }: { focus: Focus }) {
  return (
    <div className="mb-4 grid grid-cols-[80px_minmax(0,1fr)] items-center gap-3.5 md:grid-cols-[96px_minmax(0,1fr)] md:gap-4.5">
      <MinutesRing minutes={minutes} color={event.color} label={now ? 'min left' : 'min'} className="w-20 shrink-0 md:w-24" />
      <div className="min-w-0">
        <p className="text-label eyebrow" style={{ color: event.color }}>
          {now ? 'Now' : 'Next'} · {event.calendar}
        </p>
        <p className="my-0.5 text-heading leading-tight font-semibold tracking-tight md:text-stat">{event.title}</p>
        <p className="text-muted">
          {now ? `until ${formatTime(event.end!)}` : `${formatTime(event.start!)}${event.end ? ` to ${formatTime(event.end)}` : ''}`}
        </p>
      </div>
    </div>
  )
}

function planText(plan: DayPlan): string {
  if (plan.eventsLeft) return `${plan.eventsLeft} ${plan.eventsLeft === 1 ? 'event' : 'events'} to go`
  return plan.eventsDone ? 'Nothing more planned' : 'Nothing planned'
}

/**
 * Your day on Home (plan.md M38), one card for the calendar, the reminders, the todos that
 * press and the birthdays: the day as a ribbon, what is still to come today, then what is
 * coming up this week. Reminders and todos are ticked off here; past events are only counted.
 */
export function YourDayCard({ calendar, reminders, todos, birthdays, now }: Props) {
  const sources = [
    { name: 'the calendar', ...calendar },
    { name: 'reminders', ...reminders },
    { name: 'todos', ...todos },
    { name: 'birthdays', ...birthdays },
  ]
  const answered = sources.some((s) => s.data)
  const today = calendar.data?.date === localDate(now) ? calendar.data : undefined
  const plan = dayPlan({ calendar: today, reminders: reminders.data, todos: todos.data, birthdays: birthdays.data }, now)
  // A calendar that failed by itself is named; so is a whole source.
  const missing = [...sources.filter((s) => s.error && !s.data).map((s) => s.name), ...Object.keys(today?.errors ?? {})]
  const old = sources.filter((s) => s.data?.stale).map((s) => s.name)
  const failed = reminders.failed ?? todos.failed

  function row(r: DayRow): ReactNode {
    let mark: ReactNode
    let text: ReactNode
    let side: ReactNode
    const done = r.kind === 'reminder' && r.reminder.done
    if (r.kind === 'event') {
      mark = <GlowDot color={r.event.color} className="justify-self-center" />
      text = r.event.title
      side = r.event.calendar
    } else if (r.kind === 'reminder') {
      mark = <TickButton name={r.reminder.title} done={done} disabled={reminders.busy} onClick={() => reminders.toggle(r.reminder)} />
      text = r.reminder.title
      side = 'Reminder'
    } else if (r.kind === 'todo') {
      const late = r.todo.state === 'overdue'
      mark = <TickButton name={r.todo.title} disabled={todos.busy} onClick={() => todos.tick(r.todo)} />
      text = (
        <>
          {r.todo.title}
          {r.todo.high && (
            <Tag tone="warn" size="micro" caps className="ml-2 align-[1px]">
              High
            </Tag>
          )}
        </>
      )
      side = late ? <span className="font-medium text-down">{dueText(r.todo.due, todos.data!.today)}</span> : 'Todo'
    } else {
      mark = <GlowDot tone="accent" className="justify-self-center" />
      text = birthdayText(r.birthday)
      side = 'Birthday'
    }
    return (
      <li key={r.key} data-kind={r.kind} className="grid min-h-11 grid-cols-[3.25rem_1.5rem_minmax(0,1fr)_auto] items-center gap-x-2.5 border-line-soft py-1.5 not-first:border-t">
        <span className={cn('text-small', r.when === 'Late' ? 'font-medium text-down' : r.when === 'Today' ? 'font-medium text-accent-fg' : 'text-muted')}>{r.when}</span>
        {mark}
        <span className={cn('min-w-0 break-words', done && 'text-faint line-through')}>{text}</span>
        <span className="max-w-28 truncate text-small text-faint">{side}</span>
      </li>
    )
  }

  if (!answered)
    return (
      <Card title="Your day">
        {sources.every((s) => s.error) ? <p className="text-muted">Your day is not available right now.</p> : <Loading what="your day" />}
      </Card>
    )

  return (
    <Card title="Your day" note={today && planText(plan)}>
      {plan.focus && <FocusEvent focus={plan.focus} />}
      {today && today.all_day.length > 0 && (
        <ul aria-label="All day" className="mb-3.5 flex flex-wrap gap-1.5">
          {today.all_day.map((e, i) => (
            <li
              key={`${e.calendar_id}-${i}`}
              style={{ '--c': e.color } as CSSProperties}
              className="rounded-full border border-(--c)/35 bg-(--c)/8 px-2.5 py-0.5 text-small text-(--c)"
            >
              {e.title}
            </li>
          ))}
        </ul>
      )}
      {today && today.events.length > 0 && <DayRibbon events={today.events} now={now} />}

      {plan.today.length > 0 && (
        <ul aria-label="Still to come today" className="mt-2">
          {plan.today.map(row)}
        </ul>
      )}
      {plan.coming.length > 0 && (
        <>
          <h3 id="your-day-coming" className="mt-3 text-label font-semibold text-faint">
            Coming up
          </h3>
          <ul aria-labelledby="your-day-coming">{plan.coming.map(row)}</ul>
        </>
      )}
      {!missing.length && !plan.focus && !plan.today.length && !plan.coming.length && <p className="mt-3 text-muted">Nothing to remember or do.</p>}

      <UndoBar ticked={todos.ticked} onUndo={todos.undo} busy={todos.busy} />
      {failed && (
        <p role="alert" className="mt-2 text-small text-down">
          {failed}
        </p>
      )}

      <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-small text-muted empty:hidden">
        {plan.moreTodos > 0 && (
          <Link to={PATHS.todos} className="hit font-medium text-accent-fg hover:underline">
            {plan.moreTodos} more {plan.moreTodos === 1 ? 'todo' : 'todos'} →
          </Link>
        )}
        {plan.eventsDone > 0 && (
          <span>
            {plan.eventsDone} {plan.eventsDone === 1 ? 'event' : 'events'} done today
          </span>
        )}
        {plan.laterBirthdays.length > 0 && (
          <span>Later birthdays: {plan.laterBirthdays.map((b) => `${b.name} ${shortDay(b.date, now)}`).join(', ')}</span>
        )}
      </p>
      {missing.length > 0 && <p className="mt-3 text-small text-warn">Not read just now: {missing.join(', ')}.</p>}
      {old.length > 0 && <StaleNote>Last known: {old.join(', ')}.</StaleNote>}
    </Card>
  )
}
