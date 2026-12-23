import { BACKUP_MAX_AGE_HOURS, POOL_FULL_PCT } from './attention'
import { ahead } from './countdown'
import type { CardState } from './homeOrder'
import type { Reminders } from './reminders'
import type { Todos } from './todos'
import type { Inbox } from './inbox'
import type { Playing } from './musicTypes'
import type { Countdowns, PhotoOfTheDay } from './pieceTypes'
import type { RunningOverview } from './running'
import { troubled } from './outside'
import { focusOf, todayShows } from './today'
import { localDate, trainShows } from './train'
import type { AppleDevices, ApplePlaying, Birthdays, Briefing, DnsStats, Laundry, Nas, OutsideServices, Service, Today, Train } from './types'

/** An event starting within this many minutes counts as live on Home. */
export const SOON_MINUTES = 60

/** A countdown is a calm card while one is still ahead. */
export const countdownState = (countdowns: Countdowns | undefined, now: Date): CardState =>
  ahead(countdowns?.events, now).length > 0 ? 'quiet' : 'hidden'

/** The inbox shows while anything waits to be filed (plan.md M39); never live: nothing is late. */
export const inboxState = (inbox: Inbox | undefined): CardState => (inbox?.waiting ? 'quiet' : 'hidden')

/** The photo of the day shows on its own day only: yesterday's waits for this morning's read. */
export function photoState(photo: PhotoOfTheDay | undefined, now: Date): CardState {
  if (!photo?.asset || !photo.taken) return 'hidden'
  const monthDay = `${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
  return photo.taken.slice(5) === monthDay ? 'quiet' : 'hidden'
}

/** Running shows on a day with a run or a session: live until the session is run, calm after. */
export function runningState(running: RunningOverview | undefined): CardState {
  if (!running) return 'hidden'
  if (running.today.ran) return 'quiet'
  return running.today.session ? 'live' : 'hidden'
}

export const trainState = (train: Train | undefined, now: Date): CardState =>
  trainShows(train, now) ? 'live' : 'hidden'

/**
 * Your day always shows: `now` during an event, live when something asks for you today (an event
 * within the hour, an open reminder, a todo that is due or late, a birthday), else calm.
 */
export function yourDayState(
  { calendar, reminders, todos, birthdays }: { calendar?: Today; reminders?: Reminders; todos?: Todos; birthdays?: Birthdays },
  now: Date,
): CardState {
  const focus = todayShows(calendar, now) ? focusOf(calendar.events, now) : null
  if (focus?.now) return 'now'
  const asks =
    (focus && focus.minutes <= SOON_MINUTES) ||
    reminders?.due.some((r) => !r.done) ||
    todos?.overdue ||
    todos?.due_today ||
    birthdays?.birthdays.some((b) => b.days === 0)
  return asks ? 'live' : 'quiet'
}

export const nowPlayingState = (playing: Playing | null): CardState => (playing ? 'live' : 'hidden')

export function laundryState(laundry: Laundry | undefined): CardState {
  if (!laundry?.showing) return 'hidden'
  return laundry.machines.some((m) => m.state === 'error') ? 'warn' : 'live'
}

export type PlayingRoom = AppleDevices['rooms'][number] & { playing: ApplePlaying }

/** The rooms where something plays or is paused. */
export const applePlaying = (apple: AppleDevices): PlayingRoom[] => apple.rooms.filter((r): r is PlayingRoom => r.playing !== null)

export const appleOffline = (apple: AppleDevices) => apple.rooms.flatMap((r) => r.devices).filter((d) => !d.online)

/** The Apple devices show on Today while something plays or is paused, or one is offline. */
export function appleState(apple: AppleDevices | undefined): CardState {
  if (!apple) return 'hidden'
  const rooms = applePlaying(apple)
  if (rooms.some((r) => r.playing.state === 'playing')) return 'live'
  return rooms.length || appleOffline(apple).length ? 'quiet' : 'hidden'
}

/** An outside problem is worth a look but not something the house can fix: never more than a warning. */
export const outsideState = (outside: OutsideServices | undefined): CardState =>
  outside && troubled(outside.services).length > 0 ? 'warn' : 'quiet'

export function nasState(nas: Nas | undefined): CardState {
  if (!nas) return 'quiet'
  if (nas.disks.some((d) => d.smart === 'fail')) return 'down'
  const full = nas.storage.pools.some((p) => p.used_pct >= POOL_FULL_PCT)
  return nas.stale || full || nas.disks.some((d) => d.smart === 'warn') ? 'warn' : 'quiet'
}

export function backupsState(nas: Nas | undefined, now: Date): CardState {
  if (!nas) return 'quiet'
  const { status, at } = nas.backup
  if (status === 'fail') return 'down'
  if (status === 'unknown' || !at) return 'warn'
  return now.getTime() - new Date(at).getTime() > BACKUP_MAX_AGE_HOURS * 3_600_000 ? 'warn' : 'quiet'
}

export function servicesState(services: Service[] | undefined): CardState {
  if (!services) return 'quiet'
  if (services.some((s) => s.status === 'down' || s.status === 'missing')) return 'down'
  return services.some((s) => s.status === 'unhealthy') ? 'warn' : 'quiet'
}

/** No blocking (AdGuard not answering, or paused) lets every ad through: worth a look, never down. */
export function dnsState(dns: DnsStats | undefined): CardState {
  if (!dns) return 'quiet'
  return !dns.answering || !dns.protection ? 'warn' : 'quiet'
}

/** The morning digest on the day it was written, until 09:00 (the panel's Briefing screen too):
 * live, so it leads the morning right after the train; never the hero. */
export const briefingState = (briefing: Briefing | undefined, now: Date): CardState =>
  briefing && briefing.date === localDate(now) && now < new Date(briefing.until) ? 'live' : 'hidden'
