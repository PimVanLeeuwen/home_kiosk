import { FileText, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { formatAgo, formatBytes } from '../../lib/format'
import { fileUrl, isPicture, itemTitle, type InboxItem } from '../../lib/inbox'
import { Button } from '../ui/Button'
import { iconButtonClass } from '../ui/buttonStyles'

interface Props {
  items: InboxItem[]
  /** Drops an item (after a second tap); without it the list only shows. */
  onDrop?: (id: number) => void
  busy?: boolean
}

/** The waiting items, newest first: the note, the files (a thumbnail for a picture), when. */
export function InboxList({ items, onDrop, busy }: Props) {
  const [confirming, setConfirming] = useState<number>()
  if (items.length === 0) return <p className="text-muted">Nothing waiting. Everything is filed.</p>
  return (
    <>
      <ul className="grid grid-cols-1 gap-1.5">
        {items.map((item) => (
          <li key={item.id} className="grid grid-cols-[minmax(0,1fr)] gap-2 rounded-control bg-raised/60 px-3 py-2">
            <div className="flex items-start gap-3">
              <div className="min-w-0 flex-1">
                <p className="truncate text-title">{itemTitle(item)}</p>
                {item.note?.includes('\n') && (
                  <p className="text-small whitespace-pre-line text-muted">{item.note.slice(item.note.indexOf('\n') + 1)}</p>
                )}
              </div>
              <span className="shrink-0 py-0.5 text-small text-muted">{formatAgo(item.created)}</span>
              {onDrop && confirming !== item.id && (
                <button
                  type="button"
                  aria-label={`Remove ${itemTitle(item)}`}
                  className={`${iconButtonClass} hover:text-down`}
                  disabled={busy}
                  onClick={() => setConfirming(item.id)}
                >
                  <Trash2 aria-hidden="true" className="size-4" />
                </button>
              )}
            </div>
            {item.files.length > 0 && (
              <ul aria-label={`Files of ${itemTitle(item)}`} className="flex flex-wrap gap-2">
                {item.files.map((f) => (
                  <li key={f.n}>
                    <a
                      href={fileUrl(item.id, f.n)}
                      target="_blank"
                      rel="noreferrer"
                      className="hit flex items-center gap-2 rounded-control border border-line-soft bg-card p-1 pr-2.5 text-small hover:border-faint"
                    >
                      {isPicture(f.type) ? (
                        <img src={fileUrl(item.id, f.n)} alt="" loading="lazy" className="size-10 rounded-tag object-cover" />
                      ) : (
                        <span className="grid size-10 place-items-center rounded-tag bg-raised">
                          <FileText aria-hidden="true" className="size-5 text-faint" />
                        </span>
                      )}
                      <span className="max-w-48 truncate">{f.name}</span>
                      <span className="text-faint">{formatBytes(f.size)}</span>
                    </a>
                  </li>
                ))}
              </ul>
            )}
            {onDrop && confirming === item.id && (
              <div role="group" aria-label="Remove for good?" className="flex flex-wrap items-center gap-2">
                <span className="text-small text-muted">Remove it and its files for good?</span>
                <Button size="sm" variant="danger" disabled={busy} onClick={() => onDrop(item.id)}>
                  Remove
                </Button>
                <Button size="sm" disabled={busy} onClick={() => setConfirming(undefined)}>
                  Keep
                </Button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </>
  )
}
