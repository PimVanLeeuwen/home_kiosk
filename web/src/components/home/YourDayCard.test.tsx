import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import type { ComponentProps } from 'react'
import { MemoryRouter } from 'react-router'
import type { Reminders } from '../../lib/reminders'
import type { Todo, Todos } from '../../lib/todos'
import type { Birthdays, CalendarEvent, Today } from '../../lib/types'
import type { RemindersState } from '../../lib/useReminders'
import type { TodosState } from '../../lib/useTodos'
import { YourDayCard } from './YourDayCard'

// Wednesday 14 October 2026.
const at = (h: number, m = 0) => new Date(2026, 9, 14, h, m)
const DAY = '2026-10-14'
const ev = (from: [number, number], to: [number, number], title: string, calendar: string, color: string): CalendarEvent => ({
  calendar_id: calendar, calendar, color, title, start: at(...from).toISOString(), end: at(...to).toISOString(), all_day: false,
})
const EVENTS = [
  ev([8, 0], [9, 0], 'Gym', 'Personal', '#ffb86b'),
  ev([9, 30], [10, 0], 'Standup', 'Work', '#5aa9ff'),
  ev([12, 30], [13, 30], 'Lunch with Sanne', 'Family', '#c8a0ff'),
]
const base = { as_of: at(7).toISOString(), stale: false }
const calendar = (over: Partial<Today> = {}): Today => ({ ...base, date: DAY, events: EVENTS, all_day: [], errors: {}, ...over })
const reminders = (due: Reminders['due'], over: Partial<RemindersState> = {}): RemindersState => ({
  data: { ...base, today: DAY, due, reminders: [] }, error: undefined, busy: false, failed: undefined, write: vi.fn(), toggle: vi.fn(), ...over,
})
const todo = (id: number, title: string, extra: Partial<Todo> = {}): Todo => ({
  id, title, note: 'a note', due: null, high: false, created: base.as_of, state: null, ...extra,
})
const todos = (list: Todo[], over: Partial<TodosState> = {}): TodosState => ({
  data: { ...base, today: DAY, open: list.length, overdue: 0, due_today: 0, todos: list } satisfies Todos,
  error: undefined, busy: false, failed: undefined, ticked: undefined, add: vi.fn(), change: vi.fn(), tick: vi.fn(), undo: vi.fn(), ...over,
})
const birthdays = (list: Birthdays['birthdays']): Birthdays => ({ ...base, today: DAY, birthdays: list })

function show(over: Partial<ComponentProps<typeof YourDayCard>> = {}) {
  render(
    <MemoryRouter>
      <YourDayCard
        calendar={{ data: calendar(), error: undefined }}
        reminders={reminders([])}
        todos={todos([])}
        birthdays={{ data: birthdays([]), error: undefined }}
        now={at(8, 5)}
        {...over}
      />
    </MemoryRouter>,
  )
  return screen.getByRole('region', { name: 'Your day' })
}
const rows = (name: string) => within(screen.getByRole('list', { name })).getAllByRole('listitem').map((li) => li.textContent)

describe('YourDayCard', () => {
  it('puts what is late first, then what has no time, then the day by the clock', () => {
    const card = show({
      now: at(9, 5),
      calendar: { data: calendar({ events: [EVENTS[0], EVENTS[2]] }), error: undefined },
      reminders: reminders([{ id: 1, title: 'Bins out', at: '22:00', done: false }, { id: 2, title: 'Water the plants', at: null, done: false }]),
      todos: todos([todo(1, 'Ring the plumber', { due: '2026-10-11', state: 'overdue' }), todo(2, 'Send the form', { due: DAY, state: 'today' })]),
      birthdays: { data: birthdays([{ name: 'Anna', date: DAY, days: 0, turns: 34 }]), error: undefined },
    })

    expect(rows('Still to come today')).toEqual([
      'LateRing the plumber3 days late',
      'TodayAnna turns 34Birthday',
      'TodayWater the plantsReminder',
      'TodaySend the formTodo',
      '12:30Lunch with SanneFamily',
      '22:00Bins outReminder',
    ])
    expect(card).toHaveTextContent('1 event to go')
    // A past event is only counted, and a todo's note stays on its page.
    expect(card).toHaveTextContent('1 event done today')
    expect(card).not.toHaveTextContent('Gym')
    expect(card).not.toHaveTextContent('a note')
  })

  it('shows the event under way, or the next one within the hour, large with a countdown', () => {
    let card = show({ now: at(9, 6) })
    expect(card).toHaveTextContent('Next · WorkStandup09:30 to 10:00')
    expect(within(card).getByRole('img', { name: '24 min' })).toBeInTheDocument()
    expect(rows('Still to come today')).toEqual(['12:30Lunch with SanneFamily'])
    cleanup()

    card = show({ now: at(12, 54) })
    expect(card).toHaveTextContent('Now · FamilyLunch with Sanneuntil 13:30')
    cleanup()

    // More than an hour away it is a row like the others.
    show({ now: at(10, 30) })
    expect(screen.queryByText(/^Next ·/)).not.toBeInTheDocument()
    expect(rows('Still to come today')).toEqual(['12:30Lunch with SanneFamily'])
  })

  it('looks a week ahead: the next birthday, todos due or High, the rest counted', () => {
    const card = show({
      todos: todos([
        todo(1, 'Book the hotel', { high: true }),
        todo(2, 'Send the invoice', { due: '2026-10-18' }),
        todo(3, 'Renew the passport', { due: '2026-12-01' }),
        todo(4, 'Fix the shed'),
      ]),
      birthdays: { data: birthdays([
        { name: 'Bram', date: '2026-10-17', days: 3, turns: null },
        { name: 'Cas', date: '2026-10-20', days: 6, turns: 26 },
      ]), error: undefined },
    })

    expect(rows('Coming up')).toEqual(["Sat 17Bram's birthdayBirthday", 'Sun 18Send the invoiceTodo', 'Any dayBook the hotelHighTodo'])
    expect(card).toHaveTextContent('Later birthdays: Cas Tue 20')
    expect(screen.getByRole('link', { name: '2 more todos →' })).toHaveAttribute('href', '/now/todos')
  })

  it('ticks reminders and todos off here, a reminder back on too, with Undo for a todo', () => {
    const toggle = vi.fn()
    const tick = vi.fn()
    const undo = vi.fn()
    const done = { id: 2, title: 'Plants', at: null, done: true }
    const form = todo(1, 'Send the form', { due: DAY, state: 'today' })
    show({ reminders: reminders([done], { toggle, failed: 'No such reminder.' }), todos: todos([form], { tick, undo, ticked: todo(9, 'Old one') }) })

    const plants = screen.getByRole('checkbox', { name: 'Plants done' })
    expect(plants).toHaveAttribute('aria-checked', 'true')
    expect(screen.getByText('Plants')).toHaveClass('line-through')
    fireEvent.click(plants)
    expect(toggle).toHaveBeenCalledWith(done)
    fireEvent.click(screen.getByRole('checkbox', { name: 'Send the form done' }))
    expect(tick).toHaveBeenCalledWith(form)
    expect(screen.getByRole('status')).toHaveTextContent('Done: Old one')
    fireEvent.click(screen.getByRole('button', { name: 'Undo' }))
    expect(undo).toHaveBeenCalled()
    expect(screen.getByRole('alert')).toHaveTextContent('No such reminder.')
  })

  it('draws the day as a ribbon with past blocks dimmed, and all-day events as chips', () => {
    show({ now: at(9, 6), calendar: { data: calendar({ all_day: [{ ...EVENTS[0], title: 'Autumn break', start: null, end: null, all_day: true }] }), error: undefined } })

    const blocks = screen.getByRole('img', { name: 'The day from 07:00 to 23:00' }).querySelectorAll('i')
    expect([...blocks].map((b) => b.dataset.past)).toEqual(['true', undefined, undefined])
    expect(screen.getByRole('list', { name: 'All day' })).toHaveTextContent('Autumn break')
  })

  it('says when the day is done, empty, or yesterday’s calendar is all there is', () => {
    expect(show({ now: at(22) })).toHaveTextContent('Nothing more planned')
    cleanup()

    const card = show({ calendar: { data: calendar({ events: [] }), error: undefined } })
    expect(card).toHaveTextContent('Nothing planned')
    expect(card).toHaveTextContent('Nothing to remember or do.')
    cleanup()

    const old = show({ calendar: { data: calendar({ date: '2026-10-13' }), error: undefined } })
    expect(old).not.toHaveTextContent(/Standup|planned/)
  })

  it('names what could not be read and what is old, and keeps the rest', () => {
    const card = show({
      now: at(10, 30),
      calendar: { data: calendar({ stale: true, errors: { Shifts: 'HTTP 503' } }), error: undefined },
      todos: todos([], { data: undefined, error: new Error('down') }),
    })

    expect(card).toHaveTextContent('Lunch with Sanne')
    expect(screen.getByText('Not read just now: todos, Shifts.')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Last known: the calendar.')
  })

  it('loads first, and says so when nothing answers', () => {
    const none = { data: undefined, error: undefined }
    expect(show({ calendar: none, birthdays: none, reminders: reminders([], none), todos: todos([], none) })).toHaveTextContent('Loading your day')
    cleanup()

    const down = { data: undefined, error: new Error('503') }
    expect(show({ calendar: down, birthdays: down, reminders: reminders([], down), todos: todos([], down) })).toHaveTextContent('Your day is not available right now.')
  })
})
