import { expect, test } from '@playwright/test'
import { Shell } from './shell'

const HOST = {
  as_of: new Date().toISOString(), stale: false, host: 'pve', uptime_seconds: 3 * 86_400,
  cpu_pct: 6, ram_pct: 25, mem_total_bytes: 16_000_000_000, cpu_temp_c: 52,
  temps: [{ name: 'CPU', celsius: 52 }, { name: 'Board', celsius: 27.8 }, { name: 'SSD', celsius: 41.9 }],
  battery: { charge_pct: 80, ac_online: true, status: 'Not charging', health_pct: 71, power_watts: 0 },
}

const HISTORY = [0, 10, 20].map((m) => ({
  t: new Date(Date.now() - (30 - m) * 60_000).toISOString(), cpu: 4 + m, ram: 25, temp: 50, battery: 80,
}))

test('the Proxmox page shows the second server with its temperatures and battery', async ({ page, isMobile }) => {
  await page.route('**/api/proxmox', (route) => route.fulfill({ json: HOST }))
  await page.route('**/api/proxmox/history', (route) => route.fulfill({ json: HISTORY }))
  await page.goto('/')

  // A tab of the House space, on desktop and on a phone.
  await new Shell(page).open('House', 'Proxmox', isMobile)

  await expect(page.getByText('pve · up 3 days')).toBeVisible()
  await expect(page.getByRole('region', { name: 'CPU' }).getByText('Peak 24% in 24 hours')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Temperatures' }).getByRole('meter', { name: 'SSD' })).toBeVisible()
  const power = page.getByRole('region', { name: 'Power' })
  await expect(power.getByRole('meter', { name: 'Battery charge' })).toHaveAttribute('aria-valuenow', '80')
  await expect(power).toContainText('71% of its design capacity')
})

test('House shows the Proxmox host in a row that leads to its page', async ({ page }) => {
  await page.route('**/api/proxmox', (route) => route.fulfill({ json: HOST }))
  await page.route('**/api/proxmox/history', (route) => route.fulfill({ json: HISTORY }))
  await page.route('**/api/nas', (route) => route.fulfill({ json: {
    as_of: new Date().toISOString(), stale: false, host: 'nas', uptime_seconds: 86_400, mem_total_bytes: 8e9,
    storage: { used_pct: 50, pools: [] }, cpu_pct: 10, ram_pct: 50, cpu_temp_c: 50, containers: { running: 1, total: 1 },
    disks: [], network: { rx_mbps: 1, tx_mbps: 1 }, backup: { status: 'ok', at: new Date().toISOString() },
  } }))
  await page.goto('/house')

  const row = page.getByRole('group', { name: 'Proxmox · pve' })
  await expect(row).toContainText('On mains')
  await row.getByRole('link', { name: 'Proxmox →' }).click()
  await expect(page).toHaveURL(/\/house\/proxmox$/)
})
