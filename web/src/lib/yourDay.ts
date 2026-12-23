/**
 * Your day on Home (plan.md M38): the calendar, today's reminders, the todos that press and
 * the next birthday as one list of what is still to come, then what is coming up this week.
 */

import { SOON_MINUTES } from './homeStates'
import { isoDay, localDay, type DueReminder, type Reminders } from './reminders'
import { focusOf, type Focus } from './today'
import { localDate } from './train'
import type { Todo, Todos } from './todos'
import type { Birthday, Birthdays, CalendarEvent, Today } from './types'

/** How far ahead "Coming up" looks. */
const AHEAD_DAYS = 7

export type DayRow = { key: string; when: string } & (
  | { kind: 'event'; event: CalendarEvent }
  | { kind: 'reminder'; reminder: DueReminder }
  | { kind: 'todo'; todo: Todo }
  | { kind: 'birthday'; birthday: Birthday }
)

export interface DayPlan {
  /** An event under way, or starting within the hour: shown large, with its countdown. */
  focus: Focus | null
  /** Still to come today: what is late, then what has no time, then by the clock. */
  today: DayRow[]
  /** The next birthday, and the todos due this week or marked High. */
  coming: DayRow[]
  /** The birthdays after the next one. */
  laterBirthdays: Birthday[]
  /** Today's events that have not ended, the large one included. */
  eventsLeft: number
  eventsDone: number
  /** Open todos that have no row here. */
  moreTodos: number
}

interface Sources {
  calendar?: Today
  reminders?: Reminders
  todos?: Todos
  birthdays?: Birthdays
}

const weekdayDate = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric' })
const dayMonth = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' })
const clock = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' })

/** "Sat 26" within the week, "1 Mar" after it. */
export function shortDay(iso: string, now: Date): string {
  const day = localDay(iso)
  return day.getTime() - localDay(isoDay(now)).getTime() <= AHEAD_DAYS * 86_400_000 ? weekdayDate.format(day) : dayMonth.format(day)
}

/** "Lora turns 25", or "Bram's birthday" without a birth year. */
export const birthdayText = (b: Birthday) => (b.turns !== null ? `${b.name} turns ${b.turns}` : `${b.name}'s birthday`)

const todoRow = (todo: Todo, when: string): DayRow => ({ kind: 'todo', key: `todo-${todo.id}`, when, todo })
const birthdayRow = (birthday: Birthday, when: string): DayRow => ({ kind: 'birthday', key: `birthday-${birthday.name}-${birthday.date}`, when, birthday })

export function dayPlan({ calendar, reminders, todos, birthdays }: Sources, now: Date): DayPlan {
  // Yesterday's calendar, just after midnight, waits for the next read.
  const events = calendar?.date === localDate(now) ? calendar.events : []
  const left = events.filter((e) => new Date(e.end ?? e.start!).getTime() > now.getTime())
  const next = focusOf(events, now)
  const focus = next && (next.now || next.minutes <= SOON_MINUTES) ? next : null

  const due = reminders?.due ?? []
  const open = todos?.todos ?? []
  const people = birthdays?.birthdays ?? []

  const timed: DayRow[] = [
    ...left
      .filter((e) => e !== focus?.event)
      .map((event, i): DayRow => ({ kind: 'event', key: `event-${event.calendar_id}-${event.start}-${i}`, when: clock.format(new Date(event.start!)), event })),
    ...due.filter((r) => r.at).map((reminder): DayRow => ({ kind: 'reminder', key: `reminder-${reminder.id}`, when: reminder.at!, reminder })),
  ].sort((a, b) => a.when.localeCompare(b.when))

  const todayRows: DayRow[] = [
    ...open.filter((t) => t.state === 'overdue').map((t) => todoRow(t, 'Late')),
    ...people.filter((b) => b.days === 0).map((b) => birthdayRow(b, 'Today')),
    ...due.filter((r) => !r.at).map((reminder): DayRow => ({ kind: 'reminder', key: `reminder-${reminder.id}`, when: 'Today', reminder })),
    ...open.filter((t) => t.state === 'today').map((t) => todoRow(t, 'Today')),
    ...timed,
  ]

  const last = isoDay(new Date(now.getFullYear(), now.getMonth(), now.getDate() + AHEAD_DAYS))
  const ahead = people.filter((b) => b.days > 0).sort((a, b) => a.days - b.days)
  const pressing = open.filter((t) => !t.state && ((t.due && t.due <= last) || t.high))
  const coming = [
    ...ahead.slice(0, 1).map((b) => ({ day: b.date, row: birthdayRow(b, shortDay(b.date, now)) })),
    // A High todo without a day comes last, but it does show.
    ...pressing.map((t) => ({ day: t.due ?? '9999', row: todoRow(t, t.due ? shortDay(t.due, now) : 'Any day') })),
  ]
    .sort((a, b) => a.day.localeCompare(b.day))
    .map(({ row }) => row)

  return {
    focus,
    today: todayRows,
    coming,
    laterBirthdays: ahead.slice(1),
    eventsLeft: left.length,
    eventsDone: events.length - left.length,
    moreTodos: open.filter((t) => !t.state).length - pressing.length,
  }
}
