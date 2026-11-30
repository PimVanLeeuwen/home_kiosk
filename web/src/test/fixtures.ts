import type { BackupHistory, BackupRun, DatabaseDumps, GitHubMirror, IncomingBackups, MirroredRepo, Nas, Portfolio, Proxmox, ServicesResponse, Tailnet, TailnetDevice } from '../lib/types'

/** Shared API fixtures for page tests. Times are relative to now so "today" holds. */
export function nasFixture(over: Partial<Nas> = {}): Nas {
  const backupAt = new Date()
  backupAt.setHours(Math.min(backupAt.getHours(), 3), 31, 0, 0)
  return {
    as_of: new Date().toISOString(),
    stale: false,
    host: 'dev-minotaur',
    storage: {
      used_pct: 60.9,
      pools: [
        { name: 'volume3', used_bytes: 1.42e12, total_bytes: 3.98e12, used_pct: 35.7, free_bytes: 2.56e12 },
        { name: 'volume1', used_bytes: 7.7e10, total_bytes: 4.8e11, used_pct: 15.9, free_bytes: 4e11 },
      ],
    },
    cpu_pct: 11.2,
    ram_pct: 24.1,
    cpu_temp_c: 44,
    containers: { running: 37, total: 37 },
    disks: [{ name: 'sda', temp_c: 35, smart: 'ok' }],
    network: { rx_mbps: 19.2, tx_mbps: 2.4 },
    backup: { status: 'ok', at: backupAt.toISOString() },
    ...over,
  }
}

export const PORTFOLIO: Portfolio = {
  as_of: '2026-09-30T18:00:00Z',
  stale: false,
  currency: 'EUR',
  total_value: 24490.42,
  change: { day_abs: 220.1, day_pct: 0.91, month_pct: 2.44, year_pct: 11.8, all_pct: 38.2 },
  history: [
    { d: '2026-09-28', v: 24000 },
    { d: '2026-09-29', v: 24270 },
    { d: '2026-09-30', v: 24490 },
  ],
  holdings: [
    { symbol: 'VWRL', name: 'Vanguard FTSE All-World', value: 7070, day_pct: 0.6, weight_pct: 29 },
    { symbol: 'ASML', name: 'ASML Holding', value: 1527, day_pct: 4.2, weight_pct: 6 },
    { symbol: 'NVDA', name: 'NVIDIA', value: 1100, day_pct: -1.1, weight_pct: 4 },
    { symbol: 'AAPL', name: 'Apple', value: 857, day_pct: 0.1, weight_pct: 3 },
  ],
}

export const SERVICES: ServicesResponse = {
  as_of: '2026-09-30T18:00:00Z',
  stale: false,
  groups: [
    {
      name: 'Media',
      services: [
        { id: 'jellyfin', name: 'Jellyfin', group: 'Media', description: 'Media server', port: 8096, path: '/', container: 'jellyfin', widget: 'jellyfin', status: 'up', stats: [{ label: 'Streaming', value: 1, unit: 'count' }], stats_error: null },
      ],
    },
    {
      name: 'Arr',
      services: [
        { id: 'sonarr', name: 'Sonarr', group: 'Arr', description: 'TV', port: 8989, path: '/', container: 'sonarr', widget: null, status: 'up' },
      ],
    },
  ],
}

const vol = (name: string, ok = true, over: Partial<BackupRun['volumes'][number]> = {}) => ({
  name, ok, exit_code: ok ? 0 : 7, seconds: name === 'volume1' ? 241 : 1140,
  bytes: ok ? (name === 'volume1' ? 2_468_000_000 : 500_000_000) : 10, transfers: ok ? 118 : 0,
  checks: 5120, deletes: 3, errors: ok ? 0 : 1, last_error: ok ? null : 'quota exceeded', ...over,
})

export function backupRun(day: number, ok = true): BackupRun {
  return {
    started: `2026-09-${String(day).padStart(2, '0')}T01:00:00Z`,
    finished: `2026-09-${String(day).padStart(2, '0')}T01:23:00Z`,
    ok,
    volumes: [vol('volume1'), vol('volume3', ok)],
  }
}

/** Newest first: the 28th failed on volume3, the 27th and 26th succeeded. */
export const BACKUPS: BackupHistory = {
  as_of: '2026-09-28T12:00:00Z',
  stale: false,
  runs: [backupRun(28, false), backupRun(27), backupRun(26)],
  volumes: [
    { name: 'volume1', last_run: backupRun(28, false), last_success: '2026-09-28T01:23:00Z' },
    { name: 'volume3', last_run: backupRun(28, false), last_success: '2026-09-27T01:23:00Z' },
  ],
  next_due: '2026-09-29T01:23:00Z',
}

const mirrored = (full_name: string, over: Partial<MirroredRepo> = {}): MirroredRepo => ({
  full_name, archived: false, ok: true, error: null, mirrored_at: '2026-10-04T00:01:00Z', bytes: 4_200_000, ...over,
})

/** The last run failed one Hubble repo; the run before succeeded. */
export const MIRROR: GitHubMirror = {
  as_of: '2026-10-04T00:02:00Z',
  stale: false,
  enabled: true,
  dir: '/backups/github',
  error: null,
  owners: [
    {
      login: 'PimVanLeeuwen',
      label: 'Mine',
      repos: [mirrored('PimVanLeeuwen/home_kiosk'), mirrored('PimVanLeeuwen/nas-docker')],
      removed: ['PimVanLeeuwen/old-thing'],
      error: null,
    },
    {
      login: 'Hubble-Community-Cafe',
      label: 'Hubble',
      repos: [
        mirrored('Hubble-Community-Cafe/community-cafe-web', {
          ok: false,
          error: 'fatal: repository not found',
          mirrored_at: '2026-10-03T00:01:00Z',
        }),
      ],
      removed: [],
      error: null,
    },
  ],
  runs: [
    { started: '2026-10-04T00:00:00Z', finished: '2026-10-04T00:02:00Z', ok: false, repos: 3, failed: 1, removed: 1, bytes: 12_600_000 },
    { started: '2026-10-03T00:00:00Z', finished: '2026-10-03T00:02:00Z', ok: true, repos: 4, failed: 0, removed: 0, bytes: 13_000_000 },
  ],
  last_success: '2026-10-03T00:02:00Z',
  next_due: '2026-10-05T00:00:00Z',
}

/** A family NAS whose backup arrived last night, with one missed night before it. */
export const INCOMING: IncomingBackups = {
  as_of: '2026-11-18T09:00:00Z',
  stale: false,
  sources: [
    {
      name: 'family',
      label: 'Family NAS',
      present: true,
      error: null,
      last_change: '2026-11-17T22:10:00Z',
      bytes: 412_000_000_000,
      files: 8_412,
      max_days: 3,
      at: '22:30',
      nights: [
        { night: '2026-11-17', ok: true },
        { night: '2026-11-16', ok: false },
        { night: '2026-11-15', ok: true },
      ],
    },
  ],
}

const dumped = (name: string, label: string, over: Partial<DatabaseDumps['databases'][number]> = {}) => ({
  name, label, kind: 'pg_dump' as const, ok: true, at: '2026-10-09T00:30:05Z', bytes: 623_926, error: null,
  last_success: '2026-10-09T00:30:05Z', ...over,
})

/** Tandoor failed last night; the hub copy is fine. */
export const DUMPS: DatabaseDumps = {
  as_of: '2026-10-09T08:00:00Z',
  stale: false,
  databases: [
    dumped('ghostfolio', 'Ghostfolio'),
    dumped('tandoor', 'Tandoor', {
      ok: false, bytes: null, error: 'pg_dump: error: connection refused', last_success: '2026-10-08T00:30:04Z',
    }),
    dumped('tracearr', 'Tracearr', { bytes: 4_371_803 }),
    dumped('hub', 'Home hub', { kind: 'sqlite', at: '2026-10-09T00:45:01Z', bytes: 2_100_000 }),
  ],
  runs: [
    { started: '2026-10-09T00:30:00Z', finished: '2026-10-09T00:30:05Z', ok: false, failed: 1 },
    { started: '2026-10-08T00:30:00Z', finished: '2026-10-08T00:30:04Z', ok: true, failed: 0 },
  ],
}

const device = (d: Partial<TailnetDevice> & Pick<TailnetDevice, 'name' | 'os' | 'online'>): TailnetDevice => ({
  dns_name: `${d.name}.tail1234.ts.net`, ipv4: null, ipv6: null, last_seen: null, connection: null, relay: null,
  endpoint: null, exit_node: false, rx_bytes: 0, tx_bytes: 0, ...d,
})

export const TAILNET: Tailnet = {
  as_of: '2026-10-12T20:00:00Z',
  stale: false,
  name: 'tail1234',
  health: [],
  self: device({ name: 'dev-minotaur', os: 'linux', online: true, ipv4: '100.70.0.10', ipv6: 'fd7a:115c:a1e0::1', relay: 'ams' }),
  peers: [
    device({ name: 'appletv', os: 'tvOS', online: true, ipv4: '100.64.9.17', connection: 'direct', endpoint: '192.168.1.40:41641', exit_node: true }),
    device({ name: 'pim-iphone', os: 'iOS', online: true, ipv4: '100.88.3.51', connection: 'relay', relay: 'ams' }),
    device({
      name: 'pim-macbook', os: 'macOS', online: true, ipv4: '100.71.12.4', ipv6: 'fd7a:115c:a1e0::2',
      connection: 'direct', endpoint: '192.168.1.23:41641', rx_bytes: 1_800_000_000, tx_bytes: 412_000_000,
    }),
    device({ name: 'work-laptop', os: 'windows', online: true, ipv4: '100.110.4.9', connection: 'idle' }),
    device({ name: 'desk-pc', os: 'windows', online: false, ipv4: '100.102.7.88', last_seen: new Date(Date.now() - 5 * 3_600_000).toISOString() }),
  ],
}

/** The second server, a Proxmox VE laptop on mains. */
export const proxmoxFixture = (over: Partial<Proxmox> = {}): Proxmox => ({
  as_of: new Date().toISOString(),
  stale: false,
  host: 'pve',
  uptime_seconds: 3 * 86_400 + 60,
  cpu_pct: 6.4,
  ram_pct: 25,
  mem_total_bytes: 16_000_000_000,
  cpu_temp_c: 52,
  temps: [
    { name: 'CPU', celsius: 52 },
    { name: 'Board', celsius: 27.8 },
    { name: 'SSD', celsius: 41.9 },
  ],
  battery: { charge_pct: 80, ac_online: true, status: 'Not charging', health_pct: 71, power_watts: 0 },
  ...over,
})
