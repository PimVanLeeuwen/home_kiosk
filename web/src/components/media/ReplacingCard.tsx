import { cn } from '../../lib/cn'
import { formatAgo } from '../../lib/format'
import { episodeCode } from '../../lib/media'
import { isOpen, replacementText, type Replacement } from '../../lib/mediaLibrary'
import { Card } from '../ui/Card'
import { Tag } from '../ui/Tag'
import type { Tone } from '../ui/tones'
import { Poster } from './Poster'

const TONE: Record<Replacement['state'], Tone> = {
  searching: 'accent',
  downloading: 'accent',
  imported: 'up',
  nothing_found: 'warn',
}

function Row({ r }: { r: Replacement }) {
  const name = `${r.series} ${episodeCode(r)}`
  return (
    <li className="grid grid-cols-[34px_minmax(0,1fr)] gap-3 border-glass-line py-2.5 not-first:border-t">
      <Poster poster={r.poster} title={r.series} small />
      <div className="min-w-0">
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="truncate text-small font-medium">
            {r.series} <span className="font-normal text-muted">{episodeCode(r)}</span>
          </span>
          <Tag tone={TONE[r.state]}>{replacementText(r)}</Tag>
        </p>
        {r.state === 'downloading' && (
          <div
            role="progressbar"
            aria-label={`Replacement for ${name}`}
            aria-valuenow={Math.round(r.progress_pct ?? 0)}
            aria-valuemin={0}
            aria-valuemax={100}
            className="relative mt-1.5 h-1.5 overflow-hidden rounded-full bg-white/7"
          >
            <i
              style={{ width: `${r.progress_pct ?? 0}%` }}
              className="absolute inset-y-0 left-0 block rounded-full bg-linear-to-r from-accent to-accent-fg shadow-[0_0_10px_--alpha(var(--color-accent-line)/70%)]"
            />
          </div>
        )}
        <p className="mt-1 truncate text-small text-muted" title={r.release}>
          <span className={cn(r.release && 'line-through decoration-faint')}>{r.release || 'Unknown release'}</span>
        </p>
        {r.new_release && <p className="truncate text-small text-fg" title={r.new_release}>{r.new_release}</p>}
        <p className="text-small text-faint">
          {r.blocklisted ? 'Blocklisted' : 'Not blocklisted: Sonarr had no grab for it'}
          {` · started ${formatAgo(r.started_at)}`}
        </p>
        {r.state === 'nothing_found' && (
          <p className="mt-0.5 text-small text-muted">Sonarr keeps looking as new releases come in.</p>
        )}
      </div>
    </li>
  )
}

/** Episodes being replaced, and those finished in the last day (plan.md M41). */
export function ReplacingCard({ replacements }: { replacements: Replacement[] }) {
  const open = replacements.filter(isOpen).length
  return (
    <Card title="Replacing" note={open ? `${open} open` : 'last day'}>
      <ul>
        {replacements.map((r) => (
          <Row key={r.id} r={r} />
        ))}
      </ul>
    </Card>
  )
}
