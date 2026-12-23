import { screen, within } from '@testing-library/react'
import type { Lap } from '../lib/running'
import { overview } from '../test/runningFixtures'
import { renderRoute } from '../test/renderRoute'
import { stubApi } from '../test/stubApi'

describe('RunningPage', () => {
  it('shows the totals, the last run, the week against the plan, the next session and the bests', async () => {
    stubApi({ '/api/runs/overview': overview() })
    renderRoute('/now/running')

    const totals = await screen.findByRole('region', { name: 'Totals' })
    expect(totals).toHaveTextContent('5,2 km')
    expect(totals).toHaveTextContent('of 8,0 km planned')
    expect(totals).toHaveTextContent('+10% on the 4 before')
    expect(totals).toHaveTextContent('6 weeks')
    const last = screen.getByRole('region', { name: /Last run/ })
    expect(last).toHaveTextContent('10,4')
    expect(last).toHaveTextContent('5:12')
    expect(last).toHaveTextContent('54:08')
    expect(last).toHaveTextContent('Runna: Long Run')
    expect(within(last).getByRole('img', { name: 'The route of the last run, 10,4 km' })).toBeInTheDocument()
    expect(last.querySelector('image')).toBeNull() // no streets fetched for its area yet
    const week = screen.getByRole('region', { name: 'This week against the plan' })
    expect(within(week).getAllByRole('listitem')).toHaveLength(7)
    expect(within(week).getByRole('listitem', { name: /8,0 km planned \(Threshold Intervals\)/ })).toBeInTheDocument()
    const next = screen.getByRole('region', { name: 'Next: tomorrow, Threshold Intervals' })
    expect(next).toHaveTextContent('8,3 km · 45m - 50m')
    expect(within(next).getByRole('img', { name: /as blocks/ })).toBeInTheDocument()
    const bests = screen.getByRole('region', { name: 'Best efforts' })
    expect(bests).toHaveTextContent('23:41')
    expect(bests).toHaveTextContent('21,4 km')
    expect(screen.getByText('Rest day')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Load and fitness' })).not.toBeInTheDocument()
  })

  it('shows the load and COROS fitness as a second row of tiles', async () => {
    stubApi({
      '/api/runs/overview': overview({
        load: { ratio: 1.12, word: 'building', week: 320, weekly: 286, runs: 11, without_hr: 0, resting_hr: 48, max_hr: 189 },
        fitness: { vo2max: 52.4, vo2max_change: 1.5, race: { name: 'half', seconds: 6450, change_s: -130 } },
        trend: { since: '2026-06-22', vo2max: [['2026-11-30', 51.2], ['2026-12-14', 52.4]], threshold: [], easy: null },
      }),
    })
    renderRoute('/now/running')
    const row = await screen.findByRole('region', { name: 'Load and fitness' })
    expect(row).toHaveTextContent('1,12')
    expect(row).toHaveTextContent('52,4')
    expect(row).toHaveTextContent('1:47:30')
    expect(screen.getByRole('region', { name: 'Fitness' })).toHaveTextContent('51,2 to 52,4')
  })

  it("lays the last run over its area's streets once they are fetched", async () => {
    const base = overview()
    stubApi({ '/api/runs/overview': overview({ last: { ...base.last!, streets_at: '2026-10-26T15:00:00Z' } }) })
    renderRoute('/now/running')

    const last = await screen.findByRole('region', { name: /Last run/ })
    expect(within(last).getByRole('img', { name: 'The route of the last run, 10,4 km, over its streets' })).toBeInTheDocument()
    expect(last.querySelector('image')?.getAttribute('href')).toBe(`/api/runs/${base.last!.id}/streets?v=2026-10-26T15%3A00%3A00Z`)
  })

  it('gives a best from another year its year', async () => {
    const thisYear = new Date().getFullYear()
    stubApi({
      '/api/runs/overview': overview({
        bests: {
          '5k': { seconds: 1421, start: `${thisYear}-03-12T12:00:00Z`, id: 'a' },
          '10k': { seconds: 3002, start: `${thisYear - 1}-12-27T12:00:00Z`, id: 'b' },
          half: null,
          longest: null,
        },
      }),
    })
    renderRoute('/now/running')

    const bests = await screen.findByRole('region', { name: 'Best efforts' })
    expect(within(bests).getByText('12 Mar')).toBeInTheDocument()
    expect(within(bests).getByText(`27 Dec ${thisYear - 1}`)).toBeInTheDocument()
  })

  it('says where runs and the plan come from before there are any', async () => {
    stubApi({
      '/api/runs/overview': overview({
        last: null, next: null, has_plan: false,
        week: overview().week.map((d) => ({ ...d, planned_m: 0, done_m: 0, routes: [], sessions: [] })),
        totals: { week_m: 0, week_planned_m: 0, last4_m: 0, prev4_m: 0, streak_weeks: 0, runs_this_year: 0, year_m: 0 },
        bests: { '5k': null, '10k': null, half: null, longest: null },
      }),
    })
    renderRoute('/now/running')

    expect(await screen.findByText(/No runs yet: they arrive from COROS once it is connected/)).toBeInTheDocument()
    expect(screen.getByText(/Runna's plan shows here once its calendar feed is set/)).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: /^Next:/ })).not.toBeInTheDocument()
  })

  it('says when it is not available', async () => {
    stubApi({})
    renderRoute('/now/running')
    expect(await screen.findByText(/Running is not available/i)).toBeInTheDocument()
  })

  it("shows a COROS run's watch, form and laps against Runna's steps", async () => {
    const base = overview()
    const lap = (over: Partial<Lap>): Lap => ({
      start_s: 0, seconds: 192, metres: 800, avg_hr: 168, max_hr: 175, cadence_spm: 182, power_w: 310, intensity: 'active',
      pace_s_per_km: 240, stride_m: 1.37, step: 'work', target_s_per_km: 245, ...over,
    })
    const laps = [
      lap({ start_s: 0, seconds: 720, metres: 2000, pace_s_per_km: 360, step: 'easy', target_s_per_km: null }),
      lap({ start_s: 720 }),
      lap({ start_s: 912, seconds: 90, metres: null, pace_s_per_km: null, stride_m: null, step: 'rest', target_s_per_km: null, intensity: 'rest' }),
      lap({ start_s: 1002, pace_s_per_km: 256 }),
      lap({ start_s: 1194, seconds: 540, metres: 1500, pace_s_per_km: 360, step: 'easy', target_s_per_km: null }),
    ]
    stubApi({
      '/api/runs/overview': overview({
        last: { ...base.last!, source: 'coros', device: 'COROS PACE 4 Pro', cadence_spm: 176, power_w: 268, stride_m: 1.09, laps, laps_matched: true, session: 'Threshold Intervals' },
      }),
    })
    renderRoute('/now/running')

    const last = await screen.findByRole('region', { name: /Last run/ })
    expect(last).toHaveTextContent('COROS PACE 4 Pro')
    expect(within(last).getByLabelText('Form')).toHaveTextContent('176spm1,09 mstride268 Wpower')
    const card = screen.getByRole('region', { name: 'Laps' })
    expect(card).toHaveTextContent("against Runna's Threshold Intervals")
    const rows = within(card).getAllByRole('row').slice(1)
    expect(rows.map((r) => within(r).getByRole('rowheader').textContent)).toEqual(['Warm-up', 'Rep 1', 'Rest', 'Rep 2', 'Cool-down'])
    expect(rows[1]).toHaveTextContent('4:004:05−5')
    expect(within(rows[1]).getByText('−5')).toHaveClass('text-up')
    expect(within(rows[3]).getByText('+11')).toHaveClass('text-down')
  })

  it('shows an Apple Watch run as before: no laps, no form', async () => {
    stubApi({ '/api/runs/overview': overview() })
    renderRoute('/now/running')
    const last = await screen.findByRole('region', { name: /Last run/ })
    expect(last).toHaveTextContent('Apple Health')
    expect(within(last).queryByLabelText('Form')).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Laps' })).not.toBeInTheDocument()
  })
})
