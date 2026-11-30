import { Card } from '../ui/Card'
import { BarMeter } from '../ui/BarMeter'
import { HOT_CPU_C, WARM_CPU_C } from '../../lib/nasHealth'
import type { Proxmox } from '../../lib/types'

/** Every sensor chip's hottest reading on a scale to 100 °C, amber from 70 and red from 80. */
export function TemperaturesCard({ temps }: { temps: Proxmox['temps'] }) {
  return (
    <Card title="Temperatures">
      {temps.length === 0 ? (
        <p className="text-small text-muted">No temperature sensors reported.</p>
      ) : (
        <ul className="grid gap-3">
          {temps.map((t) => (
            <li key={t.name}>
              <BarMeter
                label={t.name}
                value={`${Math.round(t.celsius)} °C`}
                pct={t.celsius}
                tone={t.celsius >= HOT_CPU_C ? 'down' : t.celsius >= WARM_CPU_C ? 'warn' : 'accent'}
              />
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
