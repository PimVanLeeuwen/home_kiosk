import { fireEvent, render, screen } from '@testing-library/react'
import { vi } from 'vitest'
import { failWith, sentBody, stubApi } from '../../test/stubApi'
import { browser } from '../../lib/browser'
import { CorosSettings, type CorosStatus } from './CorosSettings'

const OFF: CorosStatus = { state: 'off', connected_at: null, last_poll: null, last_run: null, runs_kept: 0, error: null }
const minutesAgo = (n: number) => new Date(Date.now() - n * 60_000).toISOString()
const CONNECTED: CorosStatus = { ...OFF, state: 'connected', connected_at: minutesAgo(60), last_poll: minutesAgo(5), last_run: minutesAgo(30), runs_kept: 3 }
const LOGIN = 'https://mcpeu.coros.com/oauth2/authorize?client_id=hub-1'

describe('CorosSettings', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.useRealTimers()
    window.history.replaceState(null, '', '/')
  })

  it("sends the browser to COROS's login to connect", async () => {
    const go = vi.spyOn(browser, 'go').mockImplementation(() => {})
    const fetch = stubApi({ '/api/coros': OFF, 'POST /api/coros/connect': { url: LOGIN } })
    render(<CorosSettings />)
    expect(await screen.findByText(/COROS returns there/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Connect COROS' }))
    await vi.waitFor(() => expect(go).toHaveBeenCalledWith(LOGIN))
    expect(sentBody(fetch, 'POST', '/api/coros/connect')).toEqual({})
  })

  it('says so when COROS sent the browser back connected', async () => {
    // At midday, so "30 minutes ago" is today whenever the suite runs (CI once ran just after midnight).
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 9, 6, 12, 0))
    window.history.replaceState(null, '', '/settings/running?coros=connected')
    stubApi({ '/api/coros': { ...CONNECTED, connected_at: minutesAgo(60), last_poll: minutesAgo(5), last_run: minutesAgo(30) } })
    render(<CorosSettings />)
    expect(await screen.findByRole('heading', { name: 'COROS is connected' })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('COROS is connected.')
    expect(screen.getByText(/Looked 5 min ago; the last new run came in today .*3 runs from COROS so far/)).toBeInTheDocument()
  })

  it('looks for new runs on request and disconnects', async () => {
    stubApi({
      '/api/coros': CONNECTED,
      'POST /api/coros/check': { kept: 1, files: 1, status: { ...CONNECTED, last_poll: minutesAgo(0), runs_kept: 4 } },
      'POST /api/coros/disconnect': OFF,
    })
    render(<CorosSettings />)
    fireEvent.click(await screen.findByRole('button', { name: 'Look for new runs' }))
    expect(await screen.findByRole('status')).toHaveTextContent('1 new run kept.')
    expect(screen.getByText(/4 runs from COROS so far/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Disconnect' }))
    expect(await screen.findByRole('button', { name: 'Connect COROS' })).toBeInTheDocument()
  })

  it("shows the hub's reason when something went wrong", async () => {
    stubApi({ '/api/coros': { ...OFF, error: 'COROS asks to sign in again' } })
    render(<CorosSettings />)
    expect(await screen.findByRole('alert')).toHaveTextContent('COROS asks to sign in again.')
  })

  it('says when COROS could not be reached while connecting', async () => {
    stubApi({ '/api/coros': OFF, 'POST /api/coros/connect': failWith(502, { detail: 'COROS did not answer (ConnectTimeout)' }) })
    render(<CorosSettings />)
    fireEvent.click(await screen.findByRole('button', { name: 'Connect COROS' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('COROS did not answer')
    vi.unstubAllGlobals()
  })

  it('shows what the hub read of the daily figures', async () => {
    stubApi({
      '/api/coros': {
        ...CONNECTED,
        figures: { resting_hr: 47, vo2max: 52.4, level: null, threshold_s_per_km: 260, predictions: { half: 5998, marathon: 12580 } },
      },
    })
    render(<CorosSettings />)
    expect(
      await screen.findByText('Read from COROS: resting heart rate 47 bpm, VO2max 52,4, threshold pace 4:20 /km, 2 race predictions.'),
    ).toBeInTheDocument()
  })

  it('says when COROS gave no daily figures yet', async () => {
    stubApi({ '/api/coros': { ...CONNECTED, figures: { resting_hr: null, vo2max: null, level: null, threshold_s_per_km: null, predictions: {} } } })
    render(<CorosSettings />)
    expect(await screen.findByText(/COROS gave no daily figures yet/)).toBeInTheDocument()
  })
})
