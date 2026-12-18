import { screen, within } from '@testing-library/react'
import { isoDay, type SleepView } from '../lib/sleep'
import { renderRoute } from '../test/renderRoute'
import { stubApi } from '../test/stubApi'

const now = new Date()
const today = isoDay(now)
const yesterday = isoDay(new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1))

const night = (day: string, score: number, asleep: number) => ({
  day, score, asleep_min: asleep, in_bed_min: asleep + 10, deep_pct: 22, light_pct: 52, rem_pct: 23, awake_pct: 3,
  awake_min: 10, naps_min: 0, bed_at: `${day} 00:30`, woke_at: `${day} 07:10`, hrv_ms: 40,
})

function view(over: Partial<SleepView> = {}): SleepView {
  return {
    as_of: now.toISOString(),
    stale: false,
    connected: true,
    last: {
      ...night(today, 83, 440),
      bed_at: `${yesterday} 23:30`,
      woke_at: `${today} 07:05`,
      hrv_ms: 41,
      last_night: true,
      stages: [
        { start: '23:30', stage: 'awake', minutes: 5 },
        { start: '23:35', stage: 'light', minutes: 45 },
        { start: '00:20', stage: 'deep', minutes: 70 },
        { start: '01:30', stage: 'rem', minutes: 30 },
        { start: '02:00', stage: 'light', minutes: 305 },
      ],
    },
    nights: [night(yesterday, 52, 209), { ...night(today, 83, 440), hrv_ms: 41 }],
    average: { nights: 2, score: 68, asleep_min: 325, hrv_ms: 38 },
    ...over,
  }
}

describe('SleepPage', () => {
  it("shows last night's figures, its stages and the fortnight", async () => {
    stubApi({ '/api/sleep': view() })
    renderRoute('/now/sleep')

    const tiles = await screen.findByRole('region', { name: 'Last night' })
    expect(tiles).toHaveTextContent('83')
    expect(tiles).toHaveTextContent('+15 on the week')
    expect(tiles).toHaveTextContent('7 h 20 min')
    expect(tiles).toHaveTextContent('7 h 30 min in bed')
    expect(tiles).toHaveTextContent('23:30')
    expect(tiles).toHaveTextContent('up at 07:05')
    expect(tiles).toHaveTextContent('41 ms')
    expect(screen.getByText('Last night in')).toBeInTheDocument()

    const stages = screen.getByRole('region', { name: 'Through the night' })
    expect(within(stages).getByRole('img', { name: /Deep 1 h 10 min/ })).toBeInTheDocument()
    expect(stages).toHaveTextContent('23:30 to 07:05')
    expect(stages).toHaveTextContent('Light5 h 50 min77%')

    const fortnight = screen.getByRole('region', { name: 'Two weeks' })
    expect(within(fortnight).getAllByRole('listitem')).toHaveLength(14)
    expect(within(fortnight).getByRole('listitem', { name: /score 52, 3 h 29 min asleep/ })).toBeInTheDocument()
    expect(within(fortnight).getAllByRole('listitem', { name: /no sleep recorded/ })).toHaveLength(12)
  })

  it('shows the newest night while last night has not synced', async () => {
    const older = { ...night(yesterday, 52, 209), stages: [], last_night: false }
    stubApi({ '/api/sleep': view({ last: older }) })
    renderRoute('/now/sleep')

    expect(await screen.findByText('Last night not in yet')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Last night' })).toHaveTextContent('52')
    expect(screen.getByText("COROS has not sent this night's stages.")).toBeInTheDocument()
  })

  it('says how to get sleep in before there is any', async () => {
    stubApi({ '/api/sleep': view({ last: null, nights: [], connected: false }) })
    renderRoute('/now/sleep')

    expect(await screen.findByText('COROS is not connected')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Settings, Running' })).toHaveAttribute('href', '/settings/running')
  })

  it('says when the nights are old, and when the hub does not answer', async () => {
    stubApi({ '/api/sleep': view({ stale: true }) })
    const { unmount } = renderRoute('/now/sleep')
    expect(await screen.findByText(/COROS did not answer the last time/)).toBeInTheDocument()
    unmount()

    stubApi({})
    renderRoute('/now/sleep')
    expect(await screen.findByText('Sleep is not available right now')).toBeInTheDocument()
  })
})
