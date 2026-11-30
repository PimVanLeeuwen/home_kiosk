import { Card } from '../ui/Card'
import { Pill } from '../ui/Pill'
import { RingMeter } from '../ui/RingMeter'
import type { Proxmox } from '../../lib/types'
import { batteryState } from './battery'

/** The laptop's battery as a ring: on mains or not, what the kernel says it does, and its wear. */
export function BatteryCard({ battery }: { battery: NonNullable<Proxmox['battery']> }) {
  const state = batteryState(battery)
  return (
    <Card title="Power" actions={<Pill tone={state.tone}>{state.label}</Pill>}>
      <div className="grid grid-cols-[110px_minmax(0,1fr)] items-center gap-4 sm:grid-cols-[130px_minmax(0,1fr)] sm:gap-5">
        {battery.charge_pct != null ? (
          <RingMeter pct={battery.charge_pct} tone={state.tone} label="Battery charge" caption="charged" />
        ) : (
          <span />
        )}
        <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-small">
          <dt className="text-muted">Power</dt>
          <dd className="font-semibold">{state.label}</dd>
          <dt className="text-muted">Battery</dt>
          <dd>{battery.status ?? '–'}</dd>
          {battery.health_pct != null && (
            <>
              <dt className="text-muted">Health</dt>
              <dd>{Math.round(battery.health_pct)}% of its design capacity</dd>
            </>
          )}
          {battery.power_watts != null && battery.power_watts > 0 && (
            <>
              <dt className="text-muted">Draw</dt>
              <dd>{battery.power_watts.toLocaleString('nl-NL', { maximumFractionDigits: 1 })} W</dd>
            </>
          )}
        </dl>
      </div>
      <p className="mt-3 text-small text-faint">
        A laptop that runs as a server stays on mains; the battery carries it through a power cut.
      </p>
    </Card>
  )
}
