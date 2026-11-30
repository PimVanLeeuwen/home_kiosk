import { screen, within } from '@testing-library/react'
import type { Proxmox, ProxmoxPoint } from '../lib/types'
import { proxmoxFixture } from '../test/fixtures'
import { renderRoute } from '../test/renderRoute'
import { stubApi } from '../test/stubApi'

const point = (minute: number, over: Partial<ProxmoxPoint> = {}): ProxmoxPoint => ({
  t: new Date(Date.UTC(2026, 10, 29, 12, minute)).toISOString(),
  cpu: 4, ram: 30, temp: 45, battery: 80, ...over,
})

function setup(host: Proxmox = proxmoxFixture(), history = [point(0), point(10, { cpu: 30, battery: 78 }), point(20)]) {
  stubApi({ '/api/proxmox': host, '/api/proxmox/history': history })
  renderRoute('/house/proxmox')
}

describe('ProxmoxPage', () => {
  it('shows the host, uptime and its vital signs with 24-hour charts', async () => {
    setup()

    expect(await screen.findByText('pve · up 3 days')).toBeInTheDocument()
    expect(screen.getByText('Healthy')).toBeInTheDocument()
    const cpu = screen.getByRole('region', { name: 'CPU' })
    expect(await within(cpu).findByText('Peak 30% in 24 hours')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'Memory' })).getByText('4,0 GB of 16 GB')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'CPU temperature' })).getByText('Peak 45 °C in 24 hours')).toBeInTheDocument()
    const battery = screen.getByRole('region', { name: 'Battery' })
    expect(within(battery).getByText('On mains, lowest 78% in 24 hours')).toBeInTheDocument()
    expect(within(battery).getByRole('img', { name: 'Battery charge, last 24 hours' })).toBeInTheDocument()
  })

  it('lists every temperature sensor on a bar, amber from 70 °C', async () => {
    setup(proxmoxFixture({ temps: [{ name: 'CPU', celsius: 74 }, { name: 'SSD', celsius: 41.9 }] }))

    const temps = await screen.findByRole('region', { name: 'Temperatures' })
    expect(within(temps).getByRole('meter', { name: 'CPU' })).toHaveAttribute('aria-valuenow', '74')
    expect(within(temps).getByText('42 °C')).toBeInTheDocument()
  })

  it('shows the power: on mains, what the battery does and its wear', async () => {
    setup()

    const card = await screen.findByRole('region', { name: 'Power' })
    expect(within(card).getByRole('meter', { name: 'Battery charge' })).toHaveAttribute('aria-valuenow', '80')
    expect(within(card).getByText('Not charging')).toBeInTheDocument()
    expect(within(card).getByText('71% of its design capacity')).toBeInTheDocument()
    expect(within(card).queryByText('Draw')).toBeNull()
  })

  it('says it needs a look when the laptop is off mains, red on a low battery', async () => {
    setup(proxmoxFixture({ battery: { charge_pct: 12, ac_online: false, status: 'Discharging', health_pct: 71, power_watts: 14.2 } }))

    expect(await screen.findByText('Needs a look')).toBeInTheDocument()
    const card = screen.getByRole('region', { name: 'Power' })
    expect(within(card).getAllByText('Low battery').length).toBeGreaterThan(0)
    expect(within(card).getByText('14,2 W')).toBeInTheDocument()
  })

  it('leaves the battery out on a machine without one', async () => {
    setup(proxmoxFixture({ battery: null }))

    expect(await screen.findByRole('region', { name: 'Temperatures' })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Battery' })).toBeNull()
    expect(screen.queryByRole('region', { name: 'Power' })).toBeNull()
  })

  it('shows the last known figures when the host stopped answering', async () => {
    setup(proxmoxFixture({ stale: true }))

    expect(await screen.findByText('Showing the last known figures.')).toBeInTheDocument()
  })

  it('says when the host is not set up or not reachable', async () => {
    stubApi({})
    renderRoute('/house/proxmox')

    expect(await screen.findByText(/Proxmox host data is not available right now\./)).toBeInTheDocument()
  })

  it('is a House tab', async () => {
    setup()

    const tabs = await screen.findByRole('navigation', { name: 'House pages' })
    expect(within(tabs).getByRole('link', { name: 'Proxmox' })).toHaveAttribute('aria-current', 'page')
  })
})
