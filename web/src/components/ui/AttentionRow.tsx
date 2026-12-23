import { ChevronRight, CircleAlert, CircleCheck, TriangleAlert, X } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { cn } from '../../lib/cn'
import { PATHS } from '../../lib/paths'
import { iconButtonClass } from './buttonStyles'

const TONE = {
  warn: { icon: TriangleAlert, look: 'border-warn/30 from-warn/8', color: 'text-warn' },
  down: { icon: CircleAlert, look: 'border-down/40 from-down/8', color: 'text-down' },
} as const

interface Props {
  tone: keyof typeof TONE
  /** What needs a look, as a short sentence ("TransIP reports a problem"). */
  title: string
  /** Where and since when. */
  detail?: ReactNode
  /** Where to go about it. */
  action?: { to: string; label: string }
  /** Puts it away until it resolves. */
  onDismiss?: () => void
}

/** One thing that needs a look, at the top of an overview: its state, what and where, and the way to it. */
export function AttentionRow({ tone, title, detail, action, onDismiss }: Props) {
  const { icon: Icon, look, color } = TONE[tone]
  return (
    <div
      data-tone={tone}
      className={cn('flex flex-wrap items-center gap-x-3.5 gap-y-2 rounded-card border bg-linear-to-r to-transparent to-60% px-5 py-4', look)}
    >
      <Icon aria-hidden="true" className={cn('size-5 shrink-0', color)} strokeWidth={1.9} />
      {/* On a phone the text takes the row and the action goes under it, in line with the text. */}
      <div className="min-w-0 flex-1 basis-[calc(100%-2.25rem)] sm:basis-0">
        <p className="font-medium">{title}</p>
        {detail && <p className="text-small text-muted">{detail}</p>}
      </div>
      {(action || onDismiss) && (
        <div className="ml-8.5 flex items-center gap-1.5 sm:ml-auto">
          {action && (
            <Link
              to={action.to}
              className="pressable inline-flex min-h-10 items-center gap-1 rounded-control border border-line bg-glass px-3.5 text-small font-medium hover:border-faint pointer-coarse:min-h-11"
            >
              {action.label}
              <ChevronRight aria-hidden="true" className="size-4" />
            </Link>
          )}
          {onDismiss && (
            <button type="button" aria-label={`Dismiss: ${title}`} title="Dismiss until it resolves" onClick={onDismiss} className={iconButtonClass}>
              <X aria-hidden="true" className="size-4" />
            </button>
          )}
        </div>
      )}
    </div>
  )
}

/** Everything that is fine, folded into one quiet line under the rows that need a look; what was dismissed is counted at its end. */
export function HealthyLine({ children, link, dismissed = 0 }: { children: ReactNode; link?: { to: string; label: string }; dismissed?: number }) {
  return (
    <p className="flex items-start gap-x-2.5 text-small text-muted">
      <CircleCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-up" strokeWidth={1.9} />
      {/* The text wraps beside the tick, so on a phone the tick never has a line to itself. */}
      <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2.5 gap-y-1">
        <span>{children}</span>
        {link && (
          <Link to={link.to} className="hit font-medium text-accent-fg hover:underline">
            {link.label} →
          </Link>
        )}
        {dismissed > 0 && (
          <Link to={PATHS.alerts} className="hit font-medium text-accent-fg hover:underline">
            {dismissed} dismissed →
          </Link>
        )}
      </span>
    </p>
  )
}
