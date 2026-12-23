import { ChevronDown } from 'lucide-react'
import { useId, useState } from 'react'
import { Link } from 'react-router'
import { cn } from '../../lib/cn'
import { formatDay } from '../../lib/format'
import type { AlertMessage, AlertSettings } from '../../lib/types'
import { useApi } from '../../lib/useApi'
import { sourceLabel } from '../../lib/alertSources'
import { Card } from '../ui/Card'
import { Loading, Unavailable } from '../ui/states'
import { buttonClass } from '../ui/buttonStyles'
import { SeverityPill } from './SeverityPill'
import { GlowDot } from '../ui/GlowDot'
import { SEVERITY_TONE } from '../../lib/status'
import { Tag } from '../ui/Tag'
import { alertPath } from '../../lib/paths'

function delivery(m: AlertMessage, chatLabel: string): { text: string; className: string; mark: string; markClass: string } {
  switch (m.status) {
    case 'sent':
      if (m.channel === 'ntfy') return { text: 'Sent to your phone (ntfy)', className: 'text-faint', mark: '✓', markClass: 'text-up' }
      // Telegram took it because ntfy failed (the reason is in `error`).
      if (m.error) return { text: `Sent to ${chatLabel} on Telegram; ${m.error}`, className: 'text-warn', mark: '✓', markClass: 'text-warn' }
      return { text: `Sent to ${chatLabel}`, className: 'text-faint', mark: '✓', markClass: 'text-up' }
    case 'quiet':
      return { text: 'Sent silently to your phone (ntfy, quiet hours)', className: 'text-faint', mark: '✓', markClass: 'text-up' }
    case 'held':
      return { text: m.error ? `Held for the morning digest; ${m.error}` : 'Held for the morning digest', className: 'text-warn', mark: '◷', markClass: 'text-warn' }
    case 'digested':
      return { text: 'Sent in the morning digest', className: 'text-faint', mark: '✓', markClass: 'text-up' }
    default:
      return { text: `Not sent: ${m.error ?? 'unknown reason'}`, className: 'text-down', mark: '!', markClass: 'text-down font-bold' }
  }
}

/** A message has its own page for 7 days (M31). */
const PAGE_DAYS = 7
/** How many messages show before "Show the other N". */
const FIRST = 25

const time = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' })

/**
 * One message on two lines: its title and time, then the start of its text. A tap unfolds the whole
 * text, who sent it and where it went; what did not simply arrive says so while folded too.
 */
function MessageRow({ message: m, chatLabel, hasPage }: { message: AlertMessage; chatLabel: string; hasPage: boolean }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  const d = delivery(m, chatLabel)
  const plain = d.className === 'text-faint'
  const firstLine = m.body.split('\n').find((line) => line.trim())
  const outcome = (
    <span className="flex items-baseline gap-1.5 text-small">
      <span aria-hidden="true" className={d.markClass}>
        {d.mark}
      </span>
      <span className={d.className}>{d.text}</span>
    </span>
  )
  return (
    <li className="border-t border-line-soft first:border-t-0">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        className="group grid min-h-11 w-full grid-cols-[0.5rem_minmax(0,1fr)_auto] gap-x-3 py-2.5 text-left"
      >
        <GlowDot tone={SEVERITY_TONE[m.severity]} size="sm" className="mt-2" />
        <span className="min-w-0">
          <span className={cn('font-medium group-hover:text-accent-fg', open ? 'block' : 'line-clamp-2')}>
            {(m.severity === 'error' || m.severity === 'warning') && <span className="sr-only">{m.severity}: </span>}
            {m.title}
          </span>
          {!open && firstLine && <span className="block truncate text-small text-muted">{firstLine}</span>}
          {!open && !plain && outcome}
        </span>
        <span className="mt-0.5 flex items-start gap-1.5 text-small text-faint">
          {time.format(new Date(m.ts))}
          <ChevronDown aria-hidden="true" className={cn('mt-0.5 size-4 transition-transform motion-reduce:transition-none', open && 'rotate-180')} />
        </span>
      </button>
      <div id={id} hidden={!open} className="space-y-2 pb-4 pl-5">
        {open && (
          <>
            {m.body && <p className="text-small whitespace-pre-line text-muted">{m.body}</p>}
            <p className="flex flex-wrap items-center gap-2">
              <SeverityPill severity={m.severity} />
              <Tag variant="glass" size="micro">
                {sourceLabel(m.source)}
              </Tag>
              {outcome}
            </p>
            {hasPage && (
              <Link to={alertPath(m.id)} viewTransition className="hit inline-block text-small font-medium text-accent-fg hover:underline">
                Open message<span className="sr-only">: {m.title}</span> →
              </Link>
            )}
          </>
        )}
      </div>
    </li>
  )
}

/** Messages under the day they were sent on, in the order they came. */
function byDay(messages: AlertMessage[]): [string, AlertMessage[]][] {
  const days = new Map<string, AlertMessage[]>()
  for (const m of messages) {
    const day = formatDay(m.ts)
    days.set(day, [...(days.get(day) ?? []), m])
  }
  return [...days]
}

/** Everything the hub sent, newest first and by day, each folded to its title. */
export function MessageLog({ settings }: { settings: AlertSettings }) {
  const [category, setCategory] = useState<string | null>(null)
  const [all, setAll] = useState(false)
  // Once, when the log opens: which messages still have their page.
  const [openedAt] = useState(() => Date.now())
  const path = `/api/alerts/messages?limit=100${category ? `&category=${category}` : ''}`
  const log = useApi<AlertMessage[]>(path, 30_000)
  const chats = Object.fromEntries(settings.chats.map((c) => [c.key, c.label]))
  const messages = log.data ?? []
  const shown = all ? messages : messages.slice(0, FIRST)

  const filters: [string | null, string][] = [
    [null, 'All'],
    ...Object.entries(settings.categories),
    ['bot', 'Bot'],
  ]

  return (
    <Card title="Messages" note="Last 100">
      {/* One row that scrolls sideways on a phone, past the card's edge. */}
      <div role="group" aria-label="Show" className="-mx-1 mb-3 flex gap-1.5 overflow-x-auto px-1 pb-1 [scrollbar-width:none] lg:flex-wrap">
        {filters.map(([key, label]) => (
          <button
            key={label}
            type="button"
            aria-pressed={category === key}
            onClick={() => {
              setCategory(key)
              setAll(false)
            }}
            className={cn(
              'shrink-0 rounded-full border px-3 py-1 text-small whitespace-nowrap',
              category === key
                ? 'border-accent-line/40 bg-accent/20 text-fg'
                : 'border-glass-line bg-glass text-muted hover:text-fg',
            )}
          >
            {label}
          </button>
        ))}
      </div>

      {!log.data && (log.error ? <Unavailable what="Messages" /> : <Loading />)}
      {log.data && log.data.length === 0 && (
        <p className="py-4 text-muted">No messages yet. Everything the hub sends shows up here.</p>
      )}
      <div className="space-y-5">
        {byDay(shown).map(([day, list]) => (
          <section key={day}>
            <h3 className="mb-1 text-label eyebrow text-faint">{day}</h3>
            <ul aria-label={day}>
              {list.map((m) => (
                <MessageRow
                  key={m.id}
                  message={m}
                  chatLabel={chats[m.chat] ?? m.chat}
                  hasPage={openedAt - new Date(m.ts).getTime() < PAGE_DAYS * 86_400_000}
                />
              ))}
            </ul>
          </section>
        ))}
      </div>
      {messages.length > shown.length && (
        <button type="button" onClick={() => setAll(true)} className={cn(buttonClass('secondary'), 'mt-4 w-full')}>
          Show the other {messages.length - shown.length}
        </button>
      )}
    </Card>
  )
}
