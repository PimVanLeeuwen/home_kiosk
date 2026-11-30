import { InstrumentCard } from '../components/nas/InstrumentCard'
import { batteryState } from '../components/proxmox/battery'
import { BatteryCard } from '../components/proxmox/BatteryCard'
import { TemperaturesCard } from '../components/proxmox/TemperaturesCard'
import { PageHeader } from '../components/PageHeader'
import { AnimatedNumber } from '../components/ui/AnimatedNumber'
import { Pill } from '../components/ui/Pill'
import { Loading, StaleNote, Unavailable } from '../components/ui/states'
import { formatBytes } from '../lib/format'
import { HOT_CPU_C, proxmoxNeedsLook, WARM_CPU_C } from '../lib/nasHealth'
import type { Proxmox, ProxmoxPoint } from '../lib/types'
import { useApi } from '../lib/useApi'

const percent = (n: number) => `${Math.round(n)}%`
const celsius = (n: number) => `${Math.round(n)} °C`
/** As on the NAS page: a fifth above the day's peak, never below `floor`. */
const headroom = (top: number | null, floor = 10) => Math.min(100, Math.max(floor, (top ?? 0) * 1.2))
const TEMP_FLOOR_C = 20
const COOL = 'var(--color-data-blue)'

function peak(points: ProxmoxPoint[], key: 'cpu' | 'ram' | 'temp' | 'battery'): number | null {
  const values = points.map((p) => p[key]).filter((v): v is number => v != null)
  return values.length ? Math.max(...values) : null
}

function lowest(points: ProxmoxPoint[]): number | null {
  const values = points.map((p) => p.battery).filter((v): v is number => v != null)
  return values.length ? Math.min(...values) : null
}

/** The second server, a Proxmox VE host on a laptop: its vital signs beside the NAS's, and its battery. */
export function ProxmoxPage() {
  const host = useApi<Proxmox>('/api/proxmox', 60_000)
  const history = useApi<ProxmoxPoint[]>('/api/proxmox/history', 300_000)
  const points = history.data ?? []
  const p = host.data

  const days = p?.uptime_seconds ? Math.floor(p.uptime_seconds / 86_400) : null
  const memUsed = p?.mem_total_bytes ? (p.ram_pct / 100) * p.mem_total_bytes : null
  const battery = p?.battery
  const state = battery ? batteryState(battery) : null
  const low = lowest(points)

  return (
    <>
      <PageHeader
        title="Proxmox"
        subtitle={p ? `${p.host}${days != null ? ` · up ${days} day${days === 1 ? '' : 's'}` : ''}` : 'The second server: CPU, memory, temperatures and battery'}
        status={p && (proxmoxNeedsLook(p) ? <Pill tone="warn">Needs a look</Pill> : <Pill tone="up">Healthy</Pill>)}
      />

      {!p && (host.error ? <Unavailable what="Proxmox host data" detail="Is node_exporter running on the host?" /> : <Loading />)}

      {p && (
        <>
          <div className="grid grid-cols-2 gap-2.5 md:gap-4 xl:grid-cols-4">
            <InstrumentCard
              title="CPU"
              now={<AnimatedNumber value={p.cpu_pct} format={percent} />}
              detail={peak(points, 'cpu') != null && `Peak ${Math.round(peak(points, 'cpu')!)}% in 24 hours`}
              values={points.map((x) => x.cpu)}
              label="CPU, last 24 hours"
              max={headroom(peak(points, 'cpu'))}
            />
            <InstrumentCard
              title="Memory"
              now={<AnimatedNumber value={p.ram_pct} format={percent} />}
              detail={memUsed != null && p.mem_total_bytes ? `${formatBytes(memUsed)} of ${formatBytes(p.mem_total_bytes)}` : undefined}
              values={points.map((x) => x.ram)}
              label="Memory, last 24 hours"
              max={headroom(peak(points, 'ram'))}
            />
            <InstrumentCard
              title="CPU temperature"
              now={p.cpu_temp_c != null ? <AnimatedNumber value={p.cpu_temp_c} format={celsius} /> : '–'}
              detail={peak(points, 'temp') != null && `Peak ${Math.round(peak(points, 'temp')!)} °C in 24 hours`}
              values={points.map((x) => x.temp)}
              label="CPU temperature, last 24 hours"
              min={TEMP_FLOOR_C}
              tone={p.cpu_temp_c == null ? undefined : p.cpu_temp_c >= HOT_CPU_C ? 'down' : p.cpu_temp_c >= WARM_CPU_C ? 'warn' : undefined}
              color={COOL}
            />
            {battery && state && (
              <InstrumentCard
                title="Battery"
                now={battery.charge_pct != null ? <AnimatedNumber value={battery.charge_pct} format={percent} /> : '–'}
                detail={low != null ? `${state.label}, lowest ${Math.round(low)}% in 24 hours` : state.label}
                values={points.map((x) => x.battery)}
                label="Battery charge, last 24 hours"
                max={100}
                tone={state.tone === 'warn' || state.tone === 'down' ? state.tone : undefined}
                color="var(--color-up)"
              />
            )}
          </div>

          <div className="mt-5 grid gap-5 lg:grid-cols-2">
            <TemperaturesCard temps={p.temps} />
            {battery && <BatteryCard battery={battery} />}
          </div>
          {p.stale && <StaleNote />}
        </>
      )}
    </>
  )
}
