import { appleOffline, applePlaying } from '../../lib/homeStates'
import { PATHS } from '../../lib/paths'
import type { AppleDevices } from '../../lib/types'
import { PlayingRow } from './AppleCard'
import { CalmTile } from './CalmTile'

/**
 * What plays on the Apple TVs and HomePods, on Today only while something does or a device is
 * offline (nothing else says so); the map of the house is on the Apple devices page.
 */
export function PlayingCard({ data }: { data: AppleDevices | undefined }) {
  if (!data) return null
  const rooms = applePlaying(data)
  const offline = appleOffline(data)
  return (
    <CalmTile title="Apple devices" to={PATHS.apple} what="Apple devices" stale={data.stale}>
      {rooms.length > 0 && (
        <ul aria-label="Playing" className="grid gap-2.5">
          {rooms.map((r) => (
            <PlayingRow key={r.id} room={r} />
          ))}
        </ul>
      )}
      {offline.length > 0 && <p className="text-small text-warn not-first:mt-2.5">Offline: {offline.map((d) => d.name).join(', ')}</p>}
    </CalmTile>
  )
}
