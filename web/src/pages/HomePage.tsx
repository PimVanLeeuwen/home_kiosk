import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { AirTile } from '../components/home/AirTile'
import { PlayingCard } from '../components/home/PlayingCard'
import { BackupCard } from '../components/home/BackupCard'
import { BriefingCard } from '../components/home/BriefingCard'
import { DnsCard } from '../components/home/DnsCard'
import { CardSlot } from '../components/home/CardSlot'
import { CountdownTile } from '../components/home/CountdownTile'
import { HeroFrame } from '../components/home/HeroFrame'
import { LaundryCard } from '../components/home/LaundryCard'
import { NasCard } from '../components/home/NasCard'
import { NewsCard } from '../components/home/NewsCard'
import { NowPlayingCard } from '../components/home/NowPlayingCard'
import { PhotoCard } from '../components/home/PhotoCard'
import { RunningTile } from '../components/home/RunningTile'
import { PortfolioTile } from '../components/home/PortfolioTile'
import { InboxTile } from '../components/home/InboxTile'
import { ServicesCard } from '../components/home/ServicesCard'
import { YourDayCard } from '../components/home/YourDayCard'
import { TrainCard } from '../components/home/TrainCard'
import { WeatherTile } from '../components/home/WeatherTile'
import { OutsideServicesCard } from '../components/outside/OutsideServicesCard'
import { AttentionList } from '../components/AttentionList'
import { HealthyLine } from '../components/ui/AttentionRow'
import { CellGrid } from '../components/ui/CellGrid'
import { Headline } from '../components/ui/Headline'
import { TONE_COLOR } from '../components/ui/tones'
import { cn } from '../lib/cn'
import { backupDismissed, dnsDismissed, nasLeft, outsideLeft, servicesLeft } from '../lib/dismissed'
import { greeting } from '../lib/greeting'
import { healthySummary, homeChips } from '../lib/homeChips'
import { homeOrder, type CardState, type HomeCardId, type HomeOrder, type Span } from '../lib/homeOrder'
import {
  appleState,
  backupsState,
  briefingState,
  countdownState,
  laundryState,
  nasState,
  nowPlayingState,
  outsideState,
  photoState,
  inboxState,
  runningState,
  dnsState,
  servicesState,
  yourDayState,
  trainState,
} from '../lib/homeStates'
import { coverUrl } from '../lib/musicTypes'
import type { Countdowns, PhotoOfTheDay } from '../lib/pieceTypes'
import { coveredCards } from '../lib/incidents'
import { useOpenIncidents } from '../lib/openIncidents'
import { PATHS } from '../lib/paths'
import type { RunningOverview } from '../lib/running'
import { PROBLEM_LIGHT, skyLights } from '../lib/sky'
import { focusOf } from '../lib/today'
import { trainStatus } from '../lib/train'
import type {
  AppleDevices,
  BackupHistory,
  Birthdays,
  Briefing,
  DnsStats,
  Laundry,
  Nas,
  OutsideServices,
  ServicesResponse,
  Today,
  Train,
} from '../lib/types'
import { useApi } from '../lib/useApi'
import { useFlip } from '../lib/useFlip'
import { useHomeNowPlaying } from '../lib/useHomeNowPlaying'
import { useReminders } from '../lib/useReminders'
import { useTodos } from '../lib/useTodos'
import { useInbox } from '../lib/useInbox'

const dateLine = new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })
const clock = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' })

/** The tiles' columns when Your day is the hero and they have the full width: always full rows. */
const WIDE_TILES: Record<number, string> = {
  3: 'lg:grid-cols-3',
  4: 'lg:grid-cols-4',
  5: 'lg:grid-cols-5',
  6: 'lg:grid-cols-6',
}

/** How long the page's one staggered reveal takes, after which cards that arrive just appear. */
const REVEAL_MS = 1_200

const orderKey = (o: HomeOrder) =>
  [o.hero, ...o.lead.map((c) => `${c.id}:${c.span}`), '|', o.day, ...o.tiles, '|', ...o.rest.map((c) => `${c.id}:${c.span}`), '|', ...o.folded].join(',')

/** A card's part of the six columns on a wide screen. */
const SPAN: Record<Span, string> = { 2: 'lg:col-span-2', 3: 'lg:col-span-3', 4: 'lg:col-span-4', 6: 'lg:col-span-6' }

/**
 * Today (plan.md M38): the greeting, what needs a look (the hub's open incidents), the rest
 * folded into one healthy line, then the cards as cells (lib/homeOrder): what matters now in
 * full, Your day beside the calm cards as small tiles, and the news and what plays under them.
 */
export function HomePage() {
  const nas = useApi<Nas>('/api/nas', 60_000)
  const services = useApi<ServicesResponse>('/api/services', 30_000)
  const all = services.data?.groups.flatMap((g) => g.services)
  const train = useApi<Train>('/api/train', 30_000)
  const today = useApi<Today>('/api/calendar', 60_000)
  const laundry = useApi<Laundry>('/api/laundry', 60_000)
  const apple = useApi<AppleDevices>('/api/apple', 60_000)
  const outside = useApi<OutsideServices>('/api/outside-services', 60_000)
  const backups = useApi<BackupHistory>('/api/backups', 300_000)
  const dns = useApi<DnsStats>('/api/dns', 60_000)
  const briefing = useApi<Briefing>('/api/briefing', 300_000)
  const countdowns = useApi<Countdowns>('/api/countdown', 300_000)
  const birthdays = useApi<Birthdays>('/api/birthdays', 600_000)
  const reminders = useReminders()
  const todos = useTodos()
  const inbox = useInbox()
  const photo = useApi<PhotoOfTheDay>('/api/photo', 600_000)
  const running = useApi<RunningOverview>('/api/runs/overview', 300_000)
  const music = useHomeNowPlaying()
  const incidents = useOpenIncidents()
  const [pointerOver, setPointerOver] = useState(false)
  const [revealing, setRevealing] = useState(true)
  const page = useRef<HTMLDivElement>(null)
  const now = new Date()
  const { dismissed } = incidents

  // A dismissed problem no longer counts: its card stays folded, and the healthy line says how many there are.
  const states: Record<HomeCardId, CardState> = {
    briefing: briefingState(briefing.data, now),
    train: trainState(train.data, now),
    nowPlaying: nowPlayingState(music.playing),
    today: yourDayState({ calendar: today.data, reminders: reminders.data, todos: todos.data, birthdays: birthdays.data }, now),
    laundry: laundryState(laundry.data),
    apple: appleState(apple.data),
    photo: photoState(photo.data, now),
    countdown: countdownState(countdowns.data, now),
    inbox: inboxState(inbox.data),
    running: runningState(running.data),
    weather: 'quiet',
    news: 'quiet',
    air: 'quiet',
    portfolio: 'quiet',
    nas: nasState(nas.data && nasLeft(nas.data, dismissed)),
    services: servicesState(all && servicesLeft(all, dismissed)),
    backups: backupDismissed(backups.data, dismissed, now) ? 'quiet' : backupsState(nas.data, now),
    outside: outsideState(outside.data && outsideLeft(outside.data, dismissed)),
    dns: dns.data && dnsDismissed(dns.data, dismissed) ? 'quiet' : dnsState(dns.data),
  }
  // A house card whose problem an attention row already says stays folded: the row leads to its page.
  for (const id of coveredCards(incidents.open)) if (states[id] === 'warn' || states[id] === 'down') states[id] = 'quiet'
  const latest = homeOrder(states)

  // The order waits while the pointer is over the cards, so nothing moves under a hand.
  const key = orderKey(latest)
  const [held, setHeld] = useState({ key, order: latest })
  const hold = pointerOver
  if (!hold && held.key !== key) setHeld({ key, order: latest })
  const order = hold ? held.order : latest
  // After the first reveal, a card that arrives rises in on its own; one that leaves fades out (CardSlot).
  useFlip(page, hold ? held.key : key, !revealing)

  useEffect(() => {
    const timer = window.setTimeout(() => setRevealing(false), REVEAL_MS)
    return () => window.clearTimeout(timer)
  }, [])

  useEffect(() => {
    document.title = 'Home · Home hub'
  }, [])

  const cards: Record<HomeCardId, ReactNode> = {
    briefing: <BriefingCard data={briefing.data} />,
    train: <TrainCard data={train.data} />,
    nowPlaying: <NowPlayingCard playing={music.playing} send={music.send} pausedUntil={music.pausedUntil} hero={order.hero === 'nowPlaying'} />,
    today: <YourDayCard calendar={today} reminders={reminders} todos={todos} birthdays={birthdays} now={now} />,
    laundry: <LaundryCard data={laundry.data} />,
    apple: <PlayingCard data={apple.data} />,
    photo: <PhotoCard data={photo.data} />,
    countdown: <CountdownTile data={countdowns.data} now={now} />,
    inbox: <InboxTile data={inbox.data} />,
    running: <RunningTile data={running.data} />,
    weather: <WeatherTile />,
    news: <NewsCard />,
    air: <AirTile />,
    portfolio: <PortfolioTile />,
    nas: <NasCard nas={nas.data} error={nas.error} />,
    services: <ServicesCard services={all} error={services.error} />,
    backups: <BackupCard nas={nas.data} error={nas.error} history={backups.data} />,
    outside: <OutsideServicesCard data={outside.data} error={outside.error} />,
    dns: <DnsCard data={dns.data} error={dns.error} />,
  }

  /** The hero's own light: a problem's tone, the train's status, the music's colour, the event's calendar. */
  function heroLight(id: HomeCardId): { light: string; light2?: string; backdrop?: string | null } {
    if (states[id] === 'down') return { light: TONE_COLOR.down }
    if (states[id] === 'warn') return { light: TONE_COLOR.warn }
    if (id === 'train' && train.data) return { light: TONE_COLOR[trainStatus(train.data).tone], light2: '#6aa8f0' }
    if (id === 'nowPlaying' && music.playing)
      return { light: music.playing.colour ?? 'var(--color-data-violet)', backdrop: music.playing.cover ? coverUrl(music.playing.cover) : null }
    if (id === 'today' && today.data)
      return { light: focusOf(today.data.events, now)?.event.color ?? TONE_COLOR.accent, light2: TONE_COLOR.accent }
    return { light: TONE_COLOR.accent }
  }

  /** Live cards throw a faint light from their corner: green for laundry that is done, violet otherwise. */
  const liveLight = (id: HomeCardId) => {
    if (states[id] !== 'live' && states[id] !== 'now') return null
    return id === 'laundry' && laundry.data?.machines.some((m) => m.state === 'done') ? 'up' : 'accent'
  }

  const chips = homeChips({ nas: nas.data, services: all, backups: backups.data, outside: outside.data, dns: dns.data, attention: [], now })
  const healthy = healthySummary(chips, order.folded)
  const open = incidents.open

  let step = 0
  const reveal = () =>
    revealing ? { className: 'motion-safe:animate-rise', style: { animationDelay: `${step++ * 55}ms` } } : { className: '', style: {} }

  /** One card as a cell: it slides with the order; a live one throws a faint light from its corner. */
  const cell = (id: HomeCardId, span: string, body: ReactNode) => {
    const light = id === order.hero ? null : liveLight(id)
    const r = reveal()
    return (
      <CardSlot key={id} id={id} layer={page} style={r.style} className={cn(span, r.className)}>
        {body}
        {light && (
          <span
            aria-hidden="true"
            data-live={light}
            className={cn(
              'pointer-events-none absolute inset-0',
              light === 'up'
                ? 'bg-[radial-gradient(80%_60%_at_100%_0%,--alpha(var(--color-up)/12%),transparent_70%)]'
                : 'bg-[radial-gradient(80%_60%_at_100%_0%,--alpha(var(--color-violet)/13%),transparent_70%)]',
            )}
          />
        )}
      </CardSlot>
    )
  }

  const second = !incidents.loaded
    ? 'Checking the house…'
    : open.length === 0
      ? 'The house is quiet.'
      : `${open.length} ${open.length === 1 ? 'thing needs' : 'things need'} a look.`
  const [sky1, sky2] = skyLights(now.getHours())
  const heroDown = order.hero !== null && states[order.hero] === 'down'
  const header = reveal()
  const hero = order.hero && heroLight(order.hero)

  return (
    <div className="relative">
      {/* Two soft lights at the top that follow the time of day (red when something is down), faded out on every side;
          the grain is the page's own. */}
      <div
        aria-hidden="true"
        data-testid="sky"
        style={{ '--sky': heroDown ? PROBLEM_LIGHT : sky1, '--sky2': sky2 } as CSSProperties}
        className="pointer-events-none absolute -inset-x-4 -top-2 h-[560px] bg-[radial-gradient(50%_75%_at_12%_-8%,var(--sky),transparent_70%),radial-gradient(40%_60%_at_88%_-10%,var(--sky2),transparent_72%)] [mask-composite:intersect] [mask-image:linear-gradient(transparent,#000_20%,#000_40%,transparent),linear-gradient(90deg,transparent,#000_20%,#000_80%,transparent)] md:-inset-x-8 md:-top-8 lg:-inset-x-11 lg:-top-9"
      />
      <div className="relative">
        <div style={header.style} className={header.className}>
          <Headline lines={[`${greeting(now.getHours())}.`, second]} eyebrow={`${dateLine.format(now)} · ${clock.format(now)}`} />
          <AttentionList incidents={open} here={PATHS.today} now={now} />
          {healthy && (
            <div className="mb-6">
              <HealthyLine link={{ to: PATHS.house, label: 'House' }} dismissed={dismissed.length}>{healthy}</HealthyLine>
            </div>
          )}
        </div>
        <div ref={page} className="relative" onPointerEnter={(e) => e.pointerType === 'mouse' && setPointerOver(true)} onPointerLeave={() => setPointerOver(false)}>
          <CellGrid label="The day's cards" columns={6}>
            {order.hero &&
              hero &&
              cell(
                order.hero,
                SPAN[6],
                <HeroFrame light={hero.light} light2={hero.light2} backdrop={hero.backdrop}>
                  {cards[order.hero]}
                </HeroFrame>,
              )}
            {order.lead.map(({ id, span }) => cell(id, SPAN[span], cards[id]))}
            {order.day && cell('today', SPAN[3], cards.today)}
            {/* The tiles are one block: two in a row, equally tall and together as tall as Your day; an odd one takes its row. */}
            <div
              data-testid="tiles"
              className={cn(
                'grid min-w-0 auto-rows-fr grid-cols-2 gap-px',
                order.day
                  ? 'lg:col-span-3 [&>:last-child:nth-child(odd)]:col-span-2'
                  : cn('max-lg:[&>:last-child:nth-child(odd)]:col-span-2 lg:col-span-6', WIDE_TILES[order.tiles.length]),
              )}
            >
              {order.tiles.map((id) => cell(id, '', cards[id]))}
            </div>
            {/* On a wide screen what plays stands at the end of its row, beside the news. */}
            {order.rest.map(({ id, span }) => cell(id, cn(SPAN[span], id === 'apple' && 'lg:order-last'), cards[id]))}
          </CellGrid>
          <p className="mt-3 text-small text-faint">
            Weather from{' '}
            <a href="https://www.buienradar.nl" target="_blank" rel="noreferrer" className="hit text-muted hover:underline">
              Buienradar
            </a>
          </p>
        </div>
      </div>
    </div>
  )
}
