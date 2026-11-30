import { HOT_CPU_C, WARM_CPU_C } from '../../lib/nasHealth'
import { PATHS } from '../../lib/paths'
import type { Proxmox } from '../../lib/types'
import { useApi } from '../../lib/useApi'
import { cn } from '../../lib/cn'
import { Cell } from '../ui/CellGrid'
import { Pill } from '../ui/Pill'
import { batteryState } from './battery'

function Figure({ label, value, className }: { label: string; value: string; className?: string }) {
  return (
    <div>
      <dt className="text-small text-muted">{label}</dt>
      <dd className={cn('text-heading font-medium', className)}>{value}</dd>
    </div>
  )
}

/** House's row for the second server: CPU, memory, temperature and battery, to its page. Hidden until it is set up. */
export function ProxmoxCell() {
  const { data: p } = useApi<Proxmox>('/api/proxmox', 60_000)
  if (!p) return null
  const state = p.battery ? batteryState(p.battery) : null
  const temp = p.cpu_temp_c
  return (
    <Cell
      title={`Proxmox · ${p.host}`}
      link={{ to: PATHS.proxmox, label: 'Proxmox' }}
      actions={state && <Pill tone={state.tone}>{state.label}</Pill>}
      span="full"
    >
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Figure label="CPU" value={`${Math.round(p.cpu_pct)}%`} />
        <Figure label="Memory" value={`${Math.round(p.ram_pct)}%`} />
        <Figure
          label="CPU temperature"
          value={temp != null ? `${Math.round(temp)} °C` : '–'}
          className={temp == null ? undefined : temp >= HOT_CPU_C ? 'text-down' : temp >= WARM_CPU_C ? 'text-warn' : undefined}
        />
        <Figure label="Battery" value={p.battery?.charge_pct != null ? `${Math.round(p.battery.charge_pct)}%` : '–'} />
      </dl>
      {p.stale && <p className="mt-3 text-small text-warn">Showing the last known figures.</p>}
    </Cell>
  )
}
