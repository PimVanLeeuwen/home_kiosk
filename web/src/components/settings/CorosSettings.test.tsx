import { fireEvent, render, screen } from '@testing-library/react'
import { vi } from 'vitest'
import { failWith, stubApi } from '../../test/stubApi'
import { CorosSettings, type CorosStatus } from './CorosSettings'

const OFF: CorosStatus = {
  state: 'off', user_code: null, verify_url: null, code_until: null, connected_at: null,
  last_poll: null, last_run: null, runs_kept: 0, error: null,
}
const WAITING: CorosStatus = {
  ...OFF, state: 'waiting', user_code: 'WDJB-MJHT', verify_url: 'https://mcpeu.coros.com/activate?user_code=WDJB-MJHT',
  code_until: new Date(2026, 11, 14, 16, 10).toISOString(),
}
const minutesAgo = (n: number) => new Date(Date.now() - n * 60_000).toISOString()
const CONNECTED: CorosStatus = { ...OFF, state: 'connected', connected_at: minutesAgo(60), last_poll: minutesAgo(5), last_run: minutesAgo(30), runs_kept: 3 }

describe('CorosSettings', () => {
  it('connects with a code on COROS\'s page and notices the sign-in by itself', async () => {
    // As the hub: off until connecting, then the code waits until the owner signs in.
    let state: CorosStatus = OFF
    stubApi({
      '/api/coros': () => state,
      'POST /api/coros/connect': () => (state = WAITING),
    })
    render(<CorosSettings />)
    fireEvent.click(await screen.findByRole('button', { name: 'Connect COROS' }))

    expect(await screen.findByText('WDJB-MJHT')).toBeInTheDocument()
    expect(screen.getByText(/It works until 16:10/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: "Open COROS's page" })).toHaveAttribute('href', WAITING.verify_url)

    // While the code waits the page asks again by itself.
    state = CONNECTED
    expect(await screen.findByRole('heading', { name: 'COROS is connected' }, { timeout: 5000 })).toBeInTheDocument()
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
})
