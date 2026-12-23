import { BACKUP_MAX_AGE_HOURS } from './attention'
import type { BackupHistory, DnsStats, Incident, Nas, OutsideServices, Service } from './types'

/**
 * A dismissed alert keeps its own problem quiet on every page until it resolves, and only that
 * one: each function here takes a source's data and leaves out what was dismissed, by the keys
 * of collector/app/alerts/rules.py, so the usual checks judge what is left.
 */

/** Open warnings and errors somebody dismissed. */
export function dismissedOnes(incidents: Incident[] | undefined): Incident[] {
  if (!Array.isArray(incidents)) return []
  return incidents.filter((i) => !i.resolved_at && !!i.dismissed_at && (i.severity === 'error' || i.severity === 'warning'))
}

const has = (dismissed: Incident[], key: string) => dismissed.some((i) => i.key === key)

/** The NAS without its dismissed full pools and disk warnings. A disk that went on to fail counts again. */
export function nasLeft(nas: Nas, dismissed: Incident[]): Nas {
  return {
    ...nas,
    storage: { ...nas.storage, pools: nas.storage.pools.filter((p) => !has(dismissed, `disk_space:${p.name}`)) },
    disks: nas.disks.filter(
      (d) => !dismissed.some((i) => i.key === `smart:${d.name}` && (d.smart !== 'fail' || i.severity === 'error')),
    ),
  }
}

/** The services without the ones whose container is down or unhealthy and dismissed as such. */
export const servicesLeft = (services: Service[], dismissed: Incident[]): Service[] =>
  services.filter((s) => {
    const kind = s.status === 'down' || s.status === 'missing' ? 'down' : s.status
    return !has(dismissed, `${kind}:${s.container}`)
  })

export const outsideLeft = (outside: OutsideServices, dismissed: Incident[]): OutsideServices => ({
  ...outside,
  services: outside.services.filter((s) => !has(dismissed, `outside_services:${s.key}`)),
})

/** Whether AdGuard not answering was dismissed; blocking that is paused is another matter. */
export const dnsDismissed = (dns: DnsStats, dismissed: Incident[]): boolean => !dns.answering && has(dismissed, 'adguard')

/** Whether every volume the nightly backup missed was dismissed. */
export function backupDismissed(backups: BackupHistory | undefined, dismissed: Incident[], now: Date): boolean {
  if (has(dismissed, 'backup_missing:backup')) return true
  const missed = (backups?.volumes ?? []).filter(
    (v) =>
      !v.last_run?.ok ||
      !v.last_success ||
      now.getTime() - new Date(v.last_success).getTime() > BACKUP_MAX_AGE_HOURS * 3_600_000,
  )
  return missed.length > 0 && missed.every((v) => has(dismissed, `backup_missing:${v.name}`))
}
