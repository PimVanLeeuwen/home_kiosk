import { ExternalLink, TriangleAlert } from 'lucide-react'
import { cn } from '../lib/cn'
import { statParts, statsSummary } from '../lib/stats'
import type { Service } from '../lib/types'
import { ServiceIcon } from './ServiceIcon'
import { StatusDot } from './StatusDot'
import { Tag } from './ui/Tag'

interface Props {
  service: Service
  href: string
  /** Tile letters and position in the catalog; see uniqueMonograms and tileColour. */
  label: string
  index: number
}

export function ServiceTile({ service, href, label, index }: Props) {
  // Live stats replace the description when the widget delivers them. Two fit
  // on a tile; the tooltip has them all.
  const stats = service.stats?.length ? service.stats : null
  const fullDetail = stats ? statsSummary(stats) : service.description
  const trouble = ['down', 'missing'].includes(service.status) ? 'down' : service.status === 'unhealthy' ? 'warn' : null

  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      data-trouble={trouble ?? undefined}
      className={cn(
        'flex items-center gap-3 rounded-tile border px-3 py-2.5 transition-colors',
        trouble === 'down'
          ? 'border-down/40 bg-linear-to-br from-down/12 to-down/[0.03] hover:border-down/60'
          : trouble === 'warn'
            ? 'border-warn/35 bg-linear-to-br from-warn/11 to-warn/[0.03] hover:border-warn/55'
            : 'border-glass-line bg-glass hover:border-line',
      )}
    >
      <ServiceIcon icon={service.icon} label={label} index={index} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-small font-medium">{service.name}</span>
        {stats ? (
          // At most two chips, one line high: a chip that does not fit wraps out of sight whole,
          // never cut through its figure. The tooltip has them all. The separators keep the line readable aloud.
          <span className="mt-0.5 flex h-6 min-w-0 flex-wrap gap-1 overflow-hidden" title={fullDetail}>
            {stats.slice(0, 2).map((st, i) => {
              const [figure, word] = statParts(st)
              return (
                <span key={st.label} className="contents">
                  {i > 0 && <span className="sr-only"> · </span>}
                  <Tag variant="glass" className="max-w-full truncate">
                    <b className="font-semibold text-fg">{figure}</b> {word}
                  </Tag>
                </span>
              )
            })}
          </span>
        ) : (
          service.description && (
            <span className={cn('block truncate text-label', trouble === 'down' ? 'text-down' : 'text-muted')} title={fullDetail}>
              {trouble === 'down' ? 'Stopped' : service.description}
            </span>
          )
        )}
      </span>
      {service.stats_error && (
        <span title={`Stats: ${service.stats_error}`} className="text-warn">
          <TriangleAlert aria-hidden="true" className="size-3.5" />
          <span className="sr-only">Stats unavailable: {service.stats_error}</span>
        </span>
      )}
      {service.url ? (
        // A link has no container to report on.
        <ExternalLink aria-hidden="true" className="size-3.5 shrink-0 text-faint" />
      ) : (
        <StatusDot status={service.status} />
      )}
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  )
}
