import { ChevronDown } from 'lucide-react'
import { cn } from '../../lib/cn'
import { formatBytes, formatDuration } from '../../lib/format'
import type { DownloadGroup } from '../../lib/media'
import type { MediaDownload } from '../../lib/types'
import { Poster } from './Poster'
import { Tag } from '../ui/Tag'

const CHIP: Partial<Record<MediaDownload['state'], string>> = {
  failed: 'Failed',
  warning: 'Needs a look',
  importing: 'Importing',
  paused: 'Paused',
  queued: 'Queued',
}

/** One download (or a season's episodes as one): poster, title, what it is, a progress bar with light running along it. */
export function DownloadTile({ group }: { group: DownloadGroup }) {
  const { item, items, detail, size_bytes, progress_pct } = group
  const bad = item.state === 'failed'
  const warn = item.state === 'warning'
  const running = item.state === 'downloading'
  return (
    <li
      data-state={item.state}
      className={cn(
        'grid grid-cols-[52px_minmax(0,1fr)_auto] gap-3.5 rounded-tile border p-3',
        // With its episodes unfolded the poster and the figure stay at the top.
        items.length > 1 ? 'items-start' : 'items-center',
        bad
          ? 'border-down/40 bg-linear-to-br from-down/11 to-down/2'
          : warn
            ? 'border-warn/35 bg-linear-to-br from-warn/10 to-warn/2'
            : 'border-glass-line bg-glass',
      )}
    >
      <Poster poster={item.poster} title={item.title} />
      <div className="min-w-0">
        <p className="truncate text-body font-medium">
          {item.title}
          {CHIP[item.state] && (
            <Tag variant={bad || warn ? 'outline' : 'glass'} tone={bad ? 'down' : 'warn'} className="ml-1.5 align-[1px]">
              {CHIP[item.state]}
            </Tag>
          )}
        </p>
        <p className="text-small text-muted">{detail}</p>
        <p className="text-small text-muted">
          {formatBytes(size_bytes)}
          {item.client && ` · ${item.client}`}
        </p>
        {item.message && <p className={cn('text-small', bad ? 'text-down' : 'text-warn')}>{item.message}</p>}
        <div
          role="progressbar"
          aria-label={`${item.title} ${detail}`}
          aria-valuenow={Math.round(progress_pct)}
          aria-valuemin={0}
          aria-valuemax={100}
          className="relative mt-2 h-1.5 overflow-hidden rounded-full bg-white/7"
        >
          <i
            style={{ width: `${progress_pct}%` }}
            className={cn(
              'absolute inset-y-0 left-0 block rounded-full',
              bad
                ? 'bg-down'
                : warn
                  ? 'bg-warn shadow-[0_0_10px_--alpha(var(--color-warn)/60%)]'
                  : 'bg-linear-to-r from-accent to-accent-fg shadow-[0_0_10px_--alpha(var(--color-accent-line)/70%)]',
            )}
          >
            {running && (
              <span className="absolute inset-y-0 w-[30%] bg-linear-to-r from-transparent via-white/35 to-transparent motion-safe:animate-flow" />
            )}
          </i>
        </div>
        {items.length > 1 && (
          <details className="group mt-2 text-small">
            <summary className="hit inline-flex cursor-pointer list-none items-center gap-1 font-medium text-accent-fg hover:underline [&::-webkit-details-marker]:hidden">
              Episodes
              <ChevronDown aria-hidden="true" className="size-4 transition-transform group-open:rotate-180 motion-reduce:transition-none" />
            </summary>
            <ul aria-label={`${item.title}, ${detail}`} className="mt-1 space-y-0.5 text-muted">
              {items.map((d) => (
                <li key={d.id}>{d.detail}</li>
              ))}
            </ul>
          </details>
        )}
      </div>
      <div className="text-right">
        <b className="block text-heading font-semibold">{Math.round(progress_pct)}%</b>
        {item.time_left_seconds != null && running && (
          <span className="text-small whitespace-nowrap text-muted">{formatDuration(item.time_left_seconds)} left</span>
        )}
      </div>
    </li>
  )
}
