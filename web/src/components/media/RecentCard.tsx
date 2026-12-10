import { Replace } from 'lucide-react'
import { useState } from 'react'
import { formatAgo } from '../../lib/format'
import { episodeCode } from '../../lib/media'
import type { LibraryView, RecentEpisode, Replacement } from '../../lib/mediaLibrary'
import { iconButtonClass } from '../ui/buttonStyles'
import { Card } from '../ui/Card'
import { Tag } from '../ui/Tag'
import { EpisodePicker } from './EpisodePicker'
import { Poster } from './Poster'
import { ReplaceConfirm } from './ReplaceConfirm'

interface Props {
  library: LibraryView
  /** Episodes with a replacement still open: no button, a tag instead. */
  replacing: Set<number>
  onReplaced: (made: Replacement) => void
}

function Row({ item, asking, replacing, onAsk, onCancel, onReplaced }: {
  item: RecentEpisode
  asking: boolean
  replacing: boolean
  onAsk: () => void
  onCancel: () => void
  onReplaced: (made: Replacement) => void
}) {
  const name = `${item.series} ${episodeCode(item)}`
  return (
    <li className="border-glass-line py-2 not-first:border-t">
      <div className="grid grid-cols-[34px_minmax(0,1fr)_auto] items-center gap-3">
        <Poster poster={item.poster} title={item.series} small />
        <div className="min-w-0">
          <p className="truncate text-small font-medium">
            {item.series} <span className="font-normal text-muted">{episodeCode(item)}</span>
          </p>
          <p className="truncate text-small text-muted">
            {[item.title, item.imported_at && `added ${formatAgo(item.imported_at)}`].filter(Boolean).join(' · ')}
          </p>
        </div>
        {replacing ? (
          <Tag tone="accent">Replacing</Tag>
        ) : (
          <button
            type="button"
            className={iconButtonClass}
            aria-label={`Wrong episode: ${name}`}
            aria-expanded={asking}
            title="Wrong episode"
            onClick={asking ? onCancel : onAsk}
          >
            <Replace size={16} aria-hidden="true" />
          </button>
        )}
      </div>
      {asking && <ReplaceConfirm episodeId={item.episode_id} onCancel={onCancel} onDone={onReplaced} />}
    </li>
  )
}

/**
 * The episodes Sonarr imported lately, each with Wrong episode (plan.md M41), and a picker
 * for an older one. Wrong episode opens the confirm step under its row.
 */
export function RecentCard({ library, replacing, onReplaced }: Props) {
  const [asking, setAsking] = useState<number>()
  const done = (made: Replacement) => {
    setAsking(undefined)
    onReplaced(made)
  }

  return (
    <Card title="Recently added" note="Sonarr">
      {library.recent.length ? (
        <ul>
          {library.recent.map((item) => (
            <Row
              key={item.episode_id}
              item={item}
              asking={asking === item.episode_id}
              replacing={replacing.has(item.episode_id)}
              onAsk={() => setAsking(item.episode_id)}
              onCancel={() => setAsking(undefined)}
              onReplaced={done}
            />
          ))}
        </ul>
      ) : (
        <p className="text-muted">Nothing added lately.</p>
      )}
      <EpisodePicker series={library.series} replacing={replacing} onReplaced={onReplaced} />
    </Card>
  )
}
