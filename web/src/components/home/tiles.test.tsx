import { render as plain, screen, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { appleState, inboxState, runningState } from '../../lib/homeStates'
import type { Inbox } from '../../lib/inbox'
import type { Countdowns } from '../../lib/pieceTypes'
import { localDate } from '../../lib/running'
import type { Air, AppleDevices, ApplePlaying } from '../../lib/types'
import { overview, SESSION } from '../../test/runningFixtures'
import { failWith, stubApi } from '../../test/stubApi'
import { AirTile } from './AirTile'
import { CountdownTile } from './CountdownTile'
import { InboxTile } from './InboxTile'
import { PlayingCard } from './PlayingCard'
import { RunningTile } from './RunningTile'

const render = (ui: ReactNode) => plain(ui, { wrapper: MemoryRouter })
const region = (name: string) => screen.getByRole('region', { name })

describe('AirTile', () => {
  const AIR: Air = {
    as_of: '2026-10-21T09:17:00Z', stale: false, room: 'Living room', available: true,
    temperature: 22.9, humidity: 47, co2: 394, pm25: 2, quality: 'Good', level: 'fresh', outside: 10, history: [],
  }
  const show = (reply: unknown) => {
    stubApi({ '/api/air': reply })
    render(<AirTile />)
  }

  it.each([
    ['fresh', 394, 'Fresh', 'text-up'],
    ['stuffy', 980, 'Getting stuffy', 'text-warn'],
    ['open_window', 1420, 'Open a window', 'text-down'],
  ] as const)('shows the temperature and says %s in its colour', async (level, co2, word, className) => {
    show({ ...AIR, level, co2 })
    expect(await screen.findByText(word)).toHaveClass(className)
    expect(region('Air')).toHaveTextContent(`22,9°${co2} ppm`)
    expect(screen.getByRole('img', { name: `CO₂ ${co2} ppm, ${word.toLowerCase()}` })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Air' })).toHaveAttribute('href', '/home/air')
  })

  it('leaves out what the sensor has not reported yet', async () => {
    show({ ...AIR, co2: null, level: null })
    expect(await screen.findByText('22,9°')).toBeInTheDocument()
    expect(region('Air')).not.toHaveTextContent('ppm')
    expect(screen.queryByRole('img')).toBeNull()
  })

  it('says so when the sensor is not answering, and marks stale figures', async () => {
    show({ ...AIR, available: false, stale: true })
    expect(await screen.findByText('The sensor is not answering')).toHaveClass('text-warn')
    expect(screen.getByText('Showing the last known figures.')).toBeInTheDocument()
  })

  it('loads, then says the sensor is not available when the hub has no air data', async () => {
    show(failWith(503, { detail: 'no air data collected yet' }))
    expect(screen.getByRole('status')).toHaveTextContent('Loading…')
    expect(await screen.findByText('The air sensor is not available right now.')).toBeInTheDocument()
  })
})

describe('RunningTile', () => {
  const session = { ...SESSION, date: localDate(new Date()) }

  it("shows today's session until it is run, then the run", () => {
    const { rerender } = render(<RunningTile data={overview({ today: { ran: false, session } })} />)
    expect(region('Run today')).toHaveTextContent('8,3kmThreshold Intervals')
    expect(screen.getByRole('img', { name: /^Threshold Intervals as blocks/ })).toBeInTheDocument()

    rerender(<RunningTile data={overview({ today: { ran: true, session } })} />)
    expect(region('Ran today')).toHaveTextContent('10,4km5:12 /km · 54:08')
  })

  it('is live on a session day, calm once run, gone on a rest day', () => {
    expect(runningState(overview({ today: { ran: false, session } }))).toBe('live')
    expect(runningState(overview({ today: { ran: true, session } }))).toBe('quiet')
    expect(runningState(overview())).toBe('hidden')
    expect(runningState(undefined)).toBe('hidden')
  })
})

describe('CountdownTile', () => {
  const NOW = new Date(2026, 9, 26, 9, 0)
  const data = (dates: string[]): Countdowns => ({
    as_of: NOW.toISOString(), stale: false,
    events: dates.map((date, i) => ({ title: ['Lisbon', 'The marathon'][i], date, colour: '#e6965a', calendar: 'Home' })),
  })

  it('counts the days to the nearest countdown, a bead for each', () => {
    render(<CountdownTile data={data(['2026-11-14', '2027-03-03'])} now={NOW} />)
    const tile = region('Countdown')
    expect(tile).toHaveTextContent('19days toLisbon · Sat 14 Nov')
    expect(tile.querySelectorAll('[data-bead]')).toHaveLength(19)
  })

  it('says Today on the day itself and leaves out what has passed', () => {
    const { container, rerender } = render(<CountdownTile data={data(['2026-10-25', '2026-10-26'])} now={NOW} />)
    expect(region('Countdown')).toHaveTextContent('TodayThe marathon')
    rerender(<CountdownTile data={data(['2026-10-01'])} now={NOW} />)
    expect(container).toBeEmptyDOMElement()
  })
})

describe('InboxTile', () => {
  const inbox = (waiting: number): Inbox => ({
    as_of: '2026-12-03T09:00:00Z', stale: false, waiting,
    items: Array.from({ length: waiting }, (_, i) => ({ id: i, note: `Item ${i + 1}`, created: '2026-12-03T09:00:00Z', files: [] })),
  })

  it('counts what waits, names the newest and leads to the inbox', () => {
    render(<InboxTile data={inbox(4)} />)
    expect(region('Inbox')).toHaveTextContent('4to fileItem 1')
    expect(screen.getByRole('link', { name: 'Inbox' })).toHaveAttribute('href', '/now/inbox')
  })

  it('shows only while something waits, never as live', () => {
    expect([undefined, inbox(0), inbox(2)].map(inboxState)).toEqual(['hidden', 'hidden', 'quiet'])
  })
})

describe('PlayingCard', () => {
  const show: ApplePlaying = { state: 'playing', media: 'video', title: 'Severance', subtitle: 'S2 E7', app: 'Jellyfin', device: 'tv', artwork: false }
  const house = (playing: ApplePlaying | null, online = true): AppleDevices => ({
    as_of: '2026-12-23T19:00:00Z', stale: false,
    rooms: [{ id: 'bedroom', name: 'Bedroom', playing, devices: [{ id: 'tv', name: 'Bedroom TV', kind: 'tv', online, offline_since: null, thread: null }] }],
  })

  it('says what plays and where, without the map of the house', () => {
    render(<PlayingCard data={house({ ...show, state: 'paused' })} />)
    const row = within(screen.getByRole('list', { name: 'Playing' })).getByRole('listitem')
    expect(row).toHaveTextContent('SeverancePaused · Bedroom · S2 E7 · Jellyfin')
    expect(screen.queryByRole('img')).toBeNull()
    expect(screen.getByRole('link', { name: 'Apple devices' })).toHaveAttribute('href', '/home/apple')
  })

  it('names a device that is offline', () => {
    render(<PlayingCard data={house(null, false)} />)
    expect(screen.getByText('Offline: Bedroom TV')).toHaveClass('text-warn')
  })

  it('shows only while something plays, is paused, or a device is offline', () => {
    const states = [undefined, house(null), house(show), house({ ...show, state: 'paused' }), house(null, false)].map(appleState)
    expect(states).toEqual(['hidden', 'hidden', 'live', 'quiet', 'quiet'])
  })
})
