import { nasFixture } from '../test/fixtures'
import { backupDismissed, dismissedOnes, dnsDismissed, nasLeft, outsideLeft, servicesLeft } from './dismissed'
import { nasState, servicesState } from './homeStates'
import type { BackupHistory, DnsStats, Incident, OutsideServices, Service } from './types'

const put = (key: string, severity: Incident['severity'] = 'warning', over: Partial<Incident> = {}): Incident => ({
  key, rule: key.split(':')[0], severity, title: key, body: '', opened_at: '2026-12-16T08:00:00Z', last_seen_at: '2026-12-16T08:00:00Z',
  resolved_at: null, dismissed_at: '2026-12-16T09:00:00Z', ...over,
})
const pool = (name: string, used_pct: number) => ({ name, used_bytes: used_pct, total_bytes: 100, free_bytes: 100 - used_pct, used_pct })

describe('dismissedOnes', () => {
  it('keeps open warnings and errors that were dismissed', () => {
    const list = [put('a'), put('b', 'info'), put('c', 'error', { resolved_at: '2026-12-17T08:00:00Z' }), put('d', 'error', { dismissed_at: null })]
    expect(dismissedOnes(list).map((i) => i.key)).toEqual(['a'])
    expect(dismissedOnes(undefined)).toEqual([])
    expect(dismissedOnes({ host: 'x' } as never)).toEqual([])
  })
})

describe('what is left after a dismissal', () => {
  it('quiets the dismissed pool, not another full one', () => {
    const away = [put('disk_space:volume2')]
    const one = nasFixture({ storage: { used_pct: 60, pools: [pool('volume2', 91), pool('volume1', 16)] } })
    expect(nasState(one)).toBe('warn')
    expect(nasState(nasLeft(one, away))).toBe('quiet')
    const two = nasFixture({ storage: { used_pct: 60, pools: [pool('volume2', 91), pool('volume1', 95)] } })
    expect(nasState(nasLeft(two, away))).toBe('warn')
  })

  it('counts a disk again when its dismissed warning became a failure', () => {
    const disk = (smart: 'warn' | 'fail') => nasFixture({ disks: [{ name: 'sda', temp_c: 35, smart }] })
    expect(nasState(nasLeft(disk('warn'), [put('smart:sda')]))).toBe('quiet')
    expect(nasState(nasLeft(disk('fail'), [put('smart:sda')]))).toBe('down')
    expect(nasState(nasLeft(disk('fail'), [put('smart:sda', 'error')]))).toBe('quiet')
  })

  it('quiets a service that is down or unhealthy only for what was dismissed', () => {
    const service = (container: string, status: Service['status']) => ({ id: container, container, status }) as Service
    expect(servicesState(servicesLeft([service('sonarr', 'missing')], [put('down:sonarr', 'error')]))).toBe('quiet')
    expect(servicesState(servicesLeft([service('sonarr', 'down')], [put('unhealthy:sonarr')]))).toBe('down')
    expect(servicesState(servicesLeft([service('sonarr', 'down'), service('radarr', 'down')], [put('down:sonarr', 'error')]))).toBe('down')
  })

  it('leaves out a dismissed outside service', () => {
    const outside = { services: [{ key: 'github' }, { key: 'transip' }] } as OutsideServices
    expect(outsideLeft(outside, [put('outside_services:github')]).services.map((s) => s.key)).toEqual(['transip'])
  })

  it('quiets AdGuard not answering, never paused blocking', () => {
    expect(dnsDismissed({ answering: false } as DnsStats, [put('adguard')])).toBe(true)
    expect(dnsDismissed({ answering: true, protection: false } as DnsStats, [put('adguard')])).toBe(false)
    expect(dnsDismissed({ answering: false } as DnsStats, [])).toBe(false)
  })

  it('quiets the nightly backup once every volume it missed is dismissed', () => {
    const now = new Date('2026-12-23T12:00:00Z')
    const volume = (name: string, ok: boolean, last_success: string) => ({ name, last_run: { ok }, last_success })
    const history = (...volumes: unknown[]) => ({ volumes }) as BackupHistory
    const missed = volume('volume1', false, '2026-12-20T03:00:00Z')
    const good = volume('volume3', true, '2026-12-23T03:00:00Z')
    const away = [put('backup_missing:volume1', 'error')]
    expect(backupDismissed(history(missed, good), away, now)).toBe(true)
    expect(backupDismissed(history(missed, volume('volume3', false, '2026-12-22T11:00:00Z')), away, now)).toBe(false)
    // Another backup's alert (a dump) says nothing about the nightly one.
    expect(backupDismissed(history(missed, good), [put('backup_missing:db:x', 'error')], now)).toBe(false)
    expect(backupDismissed(undefined, away, now)).toBe(false)
    expect(backupDismissed(undefined, [put('backup_missing:backup', 'error')], now)).toBe(true)
  })
})
