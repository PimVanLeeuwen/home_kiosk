import type { Tone } from '../ui/tones'
import type { Proxmox } from '../../lib/types'

/** Below this, off mains, the battery shows in red. */
export const LOW_BATTERY_PCT = 20

type Battery = NonNullable<Proxmox['battery']>

/** On mains (green), on battery (amber), on a low battery (red), or not known. */
export function batteryState(b: Battery): { label: string; tone: Tone } {
  if (b.ac_online === true) return { label: 'On mains', tone: 'up' }
  if (b.ac_online === false) {
    const low = b.charge_pct != null && b.charge_pct < LOW_BATTERY_PCT
    return low ? { label: 'Low battery', tone: 'down' } : { label: 'On battery', tone: 'warn' }
  }
  return { label: 'Unknown', tone: 'muted' }
}
