import { fireEvent, screen, within } from '@testing-library/react'
import { vi } from 'vitest'
import type { AlertMessage, AlertRules, AlertSettings, Incident } from '../lib/types'
import { renderRoute } from '../test/renderRoute'
import { sentBody, stubApi } from '../test/stubApi'

const SETTINGS: AlertSettings = {
  routing: { backup: 'nas', updates: 'nas', uptime: 'nas', rules: 'nas', portfolio: 'portfolio', manual: 'nas' },
  quiet: { enabled: true, start: '23:00', end: '07:00' },
  categories: { backup: 'Backups', updates: 'Container updates', uptime: 'Uptime Kuma', rules: 'Hub alert rules', portfolio: 'Portfolio', manual: 'Sent from the hub' },
  chats: [{ key: 'nas', label: 'NAS alerts', configured: true }, { key: 'portfolio', label: 'Portfolio', configured: true }],
  token_set: true,
  notify_key_set: true,
}

const msg = (id: number, over: Partial<AlertMessage>): AlertMessage => ({
  id, ts: '2026-10-01T10:00:00Z', source: 'backup', category: 'backup', severity: 'ok',
  title: 'NAS backup OK', body: '', chat: 'nas', status: 'sent', error: null, sent_at: '2026-10-01T10:00:00Z', ...over,
})

const MESSAGES = [
  msg(3, { source: 'rule.disk_space', category: 'rules', severity: 'warning', title: 'volume2 is 92% full', body: '500 GB left', status: 'held' }),
  msg(2, { source: 'bot', category: 'bot', severity: 'info', title: '/status from Pim' }),
  msg(1, { severity: 'error', title: 'Backup failed', status: 'failed', error: 'Telegram answered 403' }),
]

const RULES: AlertRules = {
  rules: {
    disk_space: { enabled: true, threshold_pct: 90 },
    smart: { enabled: true },
    portfolio_move: { enabled: false, threshold_pct: 3 },
  },
  labels: { disk_space: 'Disk space', smart: 'Disk SMART', portfolio_move: 'Portfolio move' },
}

const INCIDENTS: Incident[] = [
  { key: 'disk_space:volume2', rule: 'disk_space', severity: 'warning', title: 'volume2 is 92% full', body: '500 GB left', opened_at: '2026-10-01T09:00:00Z', last_seen_at: '2026-10-01T10:00:00Z', resolved_at: null },
  { key: 'smart:sdb', rule: 'smart', severity: 'warning', title: 'Disk sdb has SMART warnings', body: '', opened_at: '2026-09-30T09:00:00Z', last_seen_at: '2026-09-30T10:00:00Z', resolved_at: '2026-09-30T11:00:00Z' },
]

function setup(over: Record<string, unknown> = {}) {
  return stubApi({
    '/api/alerts/settings': SETTINGS,
    '/api/alerts/messages?limit=100': MESSAGES,
    '/api/alerts/messages?limit=100&category=rules': [MESSAGES[0]],
    '/api/alerts/rules': RULES,
    '/api/alerts/incidents': INCIDENTS,
    ...over,
  })
}

describe('AlertsPage', () => {
  it('folds each message to its title and first line, and unfolds what happened to it', async () => {
    setup()
    renderRoute('/house/alerts')

    const log = await screen.findByRole('region', { name: 'Messages' })
    const held = await within(log).findByRole('button', { name: /volume2 is 92% full/ })
    expect(held).toHaveAttribute('aria-expanded', 'false')
    expect(held).toHaveTextContent('500 GB left')
    expect(held.querySelector('[data-tone="warn"]')).not.toBeNull()
    // What did not simply arrive says so while folded; what did stays quiet until opened.
    expect(within(log).getByText('Held for the morning digest')).toBeInTheDocument()
    const failed = within(log).getByText('Not sent: Telegram answered 403')
    expect(failed).toHaveClass('text-down')
    expect(failed.previousElementSibling).toHaveTextContent('!')
    expect(within(log).queryByText('Sent to NAS alerts')).not.toBeInTheDocument()

    fireEvent.click(within(log).getByRole('button', { name: /status from Pim/ }))
    expect(within(log).getByText('Sent to NAS alerts').previousElementSibling).toHaveTextContent('✓')
    fireEvent.click(held)
    expect(held).toHaveAttribute('aria-expanded', 'true')
    expect(within(log).getByText('Hub rule')).toBeInTheDocument()
    expect(within(log).getByText('Warning')).toBeInTheDocument()
  })

  it('groups messages by day and keeps the older ones behind a button', async () => {
    const at = (days: number) => new Date(new Date().getFullYear(), new Date().getMonth(), new Date().getDate() - days, 0, 1).toISOString()
    setup({
      '/api/alerts/messages?limit=100': Array.from({ length: 30 }, (_, i) => msg(100 - i, { title: `Message ${i}`, ts: at(i < 20 ? 0 : 1) })),
    })
    renderRoute('/house/alerts')

    const log = await screen.findByRole('region', { name: 'Messages' })
    expect(within(await within(log).findByRole('list', { name: 'Today' })).getAllByRole('listitem')).toHaveLength(20)
    expect(within(within(log).getByRole('list', { name: 'Yesterday' })).getAllByRole('listitem')).toHaveLength(5)
    fireEvent.click(within(log).getByRole('button', { name: 'Show the other 5' }))
    expect(within(within(log).getByRole('list', { name: 'Yesterday' })).getAllByRole('listitem')).toHaveLength(10)
    expect(within(log).queryByRole('button', { name: /^Show the other/ })).not.toBeInTheDocument()
  })

  it('keeps the rules, delivery and sending a message under Settings', async () => {
    setup()
    const { router } = renderRoute('/house/alerts')

    expect(await screen.findByRole('region', { name: 'Messages' })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Hub rules' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('radio', { name: 'Settings' }))
    for (const name of ['Hub rules', 'Delivery', 'Send a message', 'Bot commands']) expect(screen.getByRole('region', { name })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Messages' })).not.toBeInTheDocument()
    expect(router.state.location.search).toBe('?view=settings')
  })

  it('filters the log by category', async () => {
    const fetchMock = setup()
    renderRoute('/house/alerts')

    fireEvent.click(await screen.findByRole('button', { name: 'Hub alert rules' }))

    expect(screen.getByRole('button', { name: 'Hub alert rules' })).toHaveAttribute('aria-pressed', 'true')
    await vi.waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith('/api/alerts/messages?limit=100&category=rules', expect.anything()),
    )
  })

  it('sends a message to the chosen chat', async () => {
    const fetchMock = setup({ 'POST /api/alerts/send': msg(9, { source: 'hub', category: 'manual', title: 'Hi' }) })
    renderRoute('/house/alerts?view=settings')

    const form = await screen.findByRole('form', { name: 'Send a message' })
    fireEvent.change(within(form).getByLabelText('Message'), { target: { value: 'Hi\nfrom the hub' } })
    fireEvent.change(within(form).getByLabelText('To'), { target: { value: 'portfolio' } })
    fireEvent.submit(form)

    await vi.waitFor(() =>
      expect(sentBody(fetchMock, 'POST', '/api/alerts/send')).toEqual({ chat: 'portfolio', text: 'Hi\nfrom the hub' }),
    )
    await vi.waitFor(() => expect(within(form).getByLabelText('Message')).toHaveValue(''))
    expect(within(form).getByRole('status')).toHaveTextContent('Sent')
  })

  it('reports a message Telegram refused', async () => {
    setup({ 'POST /api/alerts/send': msg(9, { status: 'failed', error: 'No chat id set for nas' }) })
    renderRoute('/house/alerts?view=settings')

    const form = await screen.findByRole('form', { name: 'Send a message' })
    fireEvent.change(within(form).getByLabelText('Message'), { target: { value: 'Hi' } })
    fireEvent.submit(form)

    expect(await within(form).findByRole('alert')).toHaveTextContent('Not sent: No chat id set for nas')
  })

  it('dismisses an open alert until it resolves and lists it below with Undo', async () => {
    let dismissed: string | null = null
    setup({
      '/api/alerts/incidents': () => [{ ...INCIDENTS[0], dismissed_at: dismissed }, INCIDENTS[1]],
      'POST /api/alerts/incidents/dismiss': () => {
        dismissed = '2026-10-01T10:30:00Z'
        return { ok: true }
      },
      'POST /api/alerts/incidents/undismiss': () => {
        dismissed = null
        return { ok: true }
      },
    })
    renderRoute('/house/alerts')

    const open = await screen.findByRole('region', { name: 'Open alerts' })
    fireEvent.click(await within(open).findByRole('button', { name: 'Dismiss: volume2 is 92% full' }))

    // Out of the count and the open list, still there below.
    const below = await within(open).findByRole('list', { name: 'Dismissed' })
    expect(below).toHaveTextContent('volume2 is 92% full')
    expect(await within(open).findByText('All quiet')).toBeInTheDocument()
    expect(screen.queryByText('1 open')).not.toBeInTheDocument()

    fireEvent.click(within(below).getByRole('button', { name: 'Undo' }))
    expect(await screen.findByText('1 open')).toBeInTheDocument()
    expect(within(open).queryByRole('list', { name: 'Dismissed' })).not.toBeInTheDocument()
  })

  it('lists open alerts only', async () => {
    setup()
    renderRoute('/house/alerts')

    const open = await screen.findByRole('region', { name: 'Open alerts' })
    expect(await within(open).findByText('volume2 is 92% full')).toBeInTheDocument()
    expect(within(open).queryByText('Disk sdb has SMART warnings')).not.toBeInTheDocument()
    // Said once, in the page header, amber: the one open alert is a warning (one badge per fact, M38).
    expect(within(open).queryByText('1 open')).not.toBeInTheDocument()
    expect(screen.getAllByText('1 open').map((pill) => pill.classList.contains('text-warn'))).toEqual([true])
    // A warning card with a pulsing icon.
    expect(within(open).getAllByRole('listitem')[0].querySelector('.motion-safe\\:animate-halo')).not.toBeNull()
  })

  it('says all is quiet since the last alert ended, with the last seven days', async () => {
    const day = (n: number, h = 9) => new Date(new Date().getFullYear(), new Date().getMonth(), new Date().getDate() - n, h).toISOString()
    setup({
      '/api/alerts/incidents': [
        { ...INCIDENTS[0], severity: 'error', opened_at: day(3), resolved_at: day(3, 11) },
        { ...INCIDENTS[1], opened_at: day(5), resolved_at: day(5, 10) },
      ],
    })
    renderRoute('/house/alerts')

    const card = await screen.findByRole('region', { name: 'Open alerts' })
    expect(await within(card).findByText('All quiet')).toBeInTheDocument()
    expect(within(card).getByText(/^Nothing has needed you for \d+ (h|days)$/)).toBeInTheDocument()
    const dots = within(within(card).getByRole('list', { name: 'The last 7 days' })).getAllByRole('listitem')
    expect(dots.map((d) => d.querySelector('b')?.getAttribute('data-worst'))).toEqual(['none', 'warning', 'none', 'error', 'none', 'none', 'none'])
    expect(screen.getByText('All quiet', { selector: '.eyebrow' })).toBeInTheDocument()
  })

  it('puts open alerts before the messages, for a phone', async () => {
    setup()
    renderRoute('/house/alerts')
    const open = await screen.findByRole('region', { name: 'Open alerts' })
    const messages = screen.getByRole('region', { name: 'Messages' })
    expect(open.compareDocumentPosition(messages) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('edits and saves rules', async () => {
    const fetchMock = setup({ 'PUT /api/alerts/rules': RULES })
    renderRoute('/house/alerts?view=settings')

    const rules = await screen.findByRole('region', { name: 'Hub rules' })
    const save = await within(rules).findByRole('button', { name: 'Save rules' })
    expect(save).toBeDisabled()

    fireEvent.click(within(rules).getByRole('switch', { name: 'Portfolio move on' }))
    fireEvent.change(within(rules).getByLabelText(/Any pool above/), { target: { value: '85' } })
    fireEvent.click(save)

    await vi.waitFor(() =>
      expect(sentBody(fetchMock, 'PUT', '/api/alerts/rules')).toEqual({
        disk_space: { enabled: true, threshold_pct: 85 },
        smart: { enabled: true },
        portfolio_move: { enabled: true, threshold_pct: 3 },
      }),
    )
    expect(await within(rules).findByText('Rules saved')).toBeInTheDocument()
  })

  it('shows the train rule with its minutes and what else it reports', async () => {
    setup({
      '/api/alerts/rules': {
        rules: { train: { enabled: true, late_minutes: 3 } },
        labels: { train: 'Your train' },
      },
    })
    renderRoute('/house/alerts?view=settings')

    const rules = await screen.findByRole('region', { name: 'Hub rules' })
    expect(await within(rules).findByLabelText(/The morning train late by/)).toHaveValue(3)
    expect(within(rules).getByText(/skipped stops, a platform change and works on the route/)).toBeInTheDocument()
  })

  it('shows the Apple devices rule with its minutes', async () => {
    const fetchMock = setup({
      '/api/alerts/rules': {
        rules: { apple_offline: { enabled: true, offline_minutes: 10 } },
        labels: { apple_offline: 'Apple devices' },
      },
      'PUT /api/alerts/rules': RULES,
    })
    renderRoute('/house/alerts?view=settings')

    const rules = await screen.findByRole('region', { name: 'Hub rules' })
    const minutes = await within(rules).findByLabelText(/An Apple TV or HomePod offline for/)
    expect(minutes).toHaveValue(10)
    fireEvent.change(minutes, { target: { value: '30' } })
    fireEvent.click(within(rules).getByRole('button', { name: 'Save rules' }))

    await vi.waitFor(() =>
      expect(sentBody(fetchMock, 'PUT', '/api/alerts/rules')).toEqual({ apple_offline: { enabled: true, offline_minutes: 30 } }),
    )
  })

  it('shows the desk panels rule with its minutes', async () => {
    setup({
      '/api/alerts/rules': {
        rules: { desk_panels: { enabled: true, offline_minutes: 10 } },
        labels: { desk_panels: 'Desk panels' },
      },
    })
    renderRoute('/house/alerts?view=settings')

    const rules = await screen.findByRole('region', { name: 'Hub rules' })
    expect(await within(rules).findByLabelText(/A desk panel that has not asked the hub for/)).toHaveValue(10)
  })

  it('changes quiet hours and routing', async () => {
    const fetchMock = setup({ 'PUT /api/alerts/settings': SETTINGS })
    renderRoute('/house/alerts?view=settings')

    const delivery = await screen.findByRole('region', { name: 'Delivery' })
    fireEvent.change(within(delivery).getByLabelText('From'), { target: { value: '22:30' } })
    fireEvent.change(within(delivery).getByLabelText('Chat for Backups'), { target: { value: 'portfolio' } })
    fireEvent.click(within(delivery).getByRole('button', { name: 'Save' }))

    await vi.waitFor(() =>
      expect(sentBody(fetchMock, 'PUT', '/api/alerts/settings')).toMatchObject({
        quiet: { enabled: true, start: '22:30', end: '07:00' },
        routing: { backup: 'portfolio' },
      }),
    )
  })

  it('says where each message went through ntfy, and when Telegram took over', async () => {
    setup({
      '/api/alerts/settings': { ...SETTINGS, ntfy: { configured: true, enabled: true } },
      '/api/alerts/messages?limit=100': [
        msg(6, { title: 'Disk warm', channel: 'ntfy', ntfy_id: 'a1' }),
        msg(5, { title: 'Overnight note', status: 'quiet', channel: 'ntfy', ntfy_id: 'a2' }),
        msg(4, { title: 'Fell back', channel: 'telegram', error: 'ntfy failed: ntfy not reachable' }),
      ],
    })
    renderRoute('/house/alerts')

    const log = await screen.findByRole('region', { name: 'Messages' })
    const fallback = await within(log).findByText('Sent to NAS alerts on Telegram; ntfy failed: ntfy not reachable')
    expect(fallback).toHaveClass('text-warn')
    fireEvent.click(within(log).getByRole('button', { name: /Disk warm/ }))
    fireEvent.click(within(log).getByRole('button', { name: /Overnight note/ }))
    expect(within(log).getByText('Sent to your phone (ntfy)')).toBeInTheDocument()
    expect(within(log).getByText('Sent silently to your phone (ntfy, quiet hours)')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('radio', { name: 'Settings' }))
    const delivery = screen.getByRole('region', { name: 'Delivery' })
    expect(within(delivery).getByText(/the rest arrives silently/)).toBeInTheDocument()
    expect(within(delivery).getByText('Which chat gets what when ntfy fails')).toBeInTheDocument()
  })

  it('links a message to its own page for 7 days', async () => {
    setup({
      '/api/alerts/messages?limit=100': [
        msg(9, { title: 'Fresh one', ts: new Date().toISOString() }),
        msg(8, { title: 'Old one', ts: new Date(Date.now() - 8 * 86_400_000).toISOString() }),
      ],
    })
    renderRoute('/house/alerts')

    const log = await screen.findByRole('region', { name: 'Messages' })
    fireEvent.click(await within(log).findByRole('button', { name: /Fresh one/ }))
    fireEvent.click(within(log).getByRole('button', { name: /Old one/ }))
    const links = within(log).getAllByRole('link')
    expect(links).toHaveLength(1)
    expect(links[0]).toHaveAccessibleName('Open message: Fresh one →')
    expect(links[0]).toHaveAttribute('href', '/house/alerts/9')
  })

  it('switches ntfy off', async () => {
    const on = { ...SETTINGS, ntfy: { configured: true, enabled: true } }
    const fetchMock = setup({ '/api/alerts/settings': on, 'PUT /api/alerts/settings': on })
    renderRoute('/house/alerts?view=settings')

    const delivery = await screen.findByRole('region', { name: 'Delivery' })
    const toggle = within(delivery).getByRole('switch', { name: 'Send through ntfy' })
    expect(toggle).toHaveAttribute('aria-checked', 'true')
    fireEvent.click(toggle)
    expect(within(delivery).getByText('Off: everything goes to Telegram.')).toBeInTheDocument()
    fireEvent.click(within(delivery).getByRole('button', { name: 'Save' }))

    await vi.waitFor(() => expect(sentBody(fetchMock, 'PUT', '/api/alerts/settings')).toMatchObject({ ntfy: false }))
  })

  it('cannot switch ntfy on without a token', async () => {
    setup({ '/api/alerts/settings': { ...SETTINGS, ntfy: { configured: false, enabled: true } } })
    renderRoute('/house/alerts?view=settings')

    const delivery = await screen.findByRole('region', { name: 'Delivery' })
    const toggle = within(delivery).getByRole('switch', { name: 'Send through ntfy' })
    expect(toggle).toBeDisabled()
    expect(toggle).toHaveAttribute('aria-checked', 'false')
    expect(within(delivery).getByText(/No ntfy token on the hub \(NTFY_TOKEN\)/)).toBeInTheDocument()
  })

  it('says what is missing from the setup', async () => {
    setup({ '/api/alerts/settings': { ...SETTINGS, token_set: false, chats: [{ key: 'nas', label: 'NAS alerts', configured: false }] } })
    renderRoute('/house/alerts')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Not set up yet: TELEGRAM_BOT_TOKEN, the chat id for NAS alerts.',
    )
  })
})
