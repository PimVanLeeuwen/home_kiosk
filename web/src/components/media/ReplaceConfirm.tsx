import { useState } from 'react'
import { ApiError, sendJson } from '../../lib/api'
import { candidatePath, replacePath, type ReplaceCandidate, type Replacement } from '../../lib/mediaLibrary'
import { episodeCode } from '../../lib/media'
import { useApi } from '../../lib/useApi'
import { Button } from '../ui/Button'

interface Props {
  episodeId: number
  onDone: (made: Replacement) => void
  onCancel: () => void
}

/**
 * The confirm step before Replace (plan.md M41): which episode, which release goes, and
 * whether Sonarr can blocklist it. Nothing happens before Replace: the file is deleted for
 * good (Sonarr's recycle bin is off).
 */
export function ReplaceConfirm({ episodeId, onDone, onCancel }: Props) {
  const { data, error } = useApi<ReplaceCandidate>(candidatePath(episodeId))
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string>()
  const name = data ? `${data.series} ${episodeCode(data)}` : 'this episode'

  async function replace() {
    setBusy(true)
    setProblem(undefined)
    try {
      onDone(await sendJson<Replacement>('POST', replacePath(episodeId), {}))
    } catch (err) {
      setProblem(err instanceof ApiError ? err.message : 'The hub did not answer.')
      setBusy(false)
    }
  }

  return (
    <div role="group" aria-label={`Replace ${name}`} className="mt-2.5 rounded-control border border-down/30 bg-down/5 p-3 text-small">
      {!data && !error && <p className="text-muted">Asking Sonarr about this episode…</p>}
      {error && <p className="text-down">{error.message}</p>}
      {data && (
        <>
          <p className="font-medium">
            Delete {name}
            {data.title && <span className="font-normal text-muted"> · {data.title}</span>} and look for another?
          </p>
          {data.release && <p className="mt-1 font-mono text-label break-all text-muted">{data.release}</p>}
          <p className="mt-1.5 text-muted">
            {data.grab_id != null
              ? 'Sonarr blocklists this release, so it never comes back. The file is deleted for good.'
              : 'Sonarr has no record of where this file came from, so this release cannot be blocklisted and may come back. The file is deleted for good.'}
          </p>
          {data.replacing && <p className="mt-1.5 text-warn">This episode is already being replaced.</p>}
        </>
      )}
      {problem && (
        <p role="alert" className="mt-1.5 text-down">
          {problem}
        </p>
      )}
      <div className="mt-2.5 flex gap-2">
        <Button size="sm" variant="danger" disabled={!data || data.replacing || busy} onClick={replace}>
          Replace
        </Button>
        <Button size="sm" disabled={busy} onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </div>
  )
}
