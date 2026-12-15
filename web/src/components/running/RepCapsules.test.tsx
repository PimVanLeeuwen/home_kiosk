import { render, screen } from '@testing-library/react'
import type { Lap } from '../../lib/running'
import { RepCapsules } from './RepCapsules'

const lap = (over: Partial<Lap>): Lap => ({
  start_s: 0, seconds: 192, metres: 800, avg_hr: 168, max_hr: 175, cadence_spm: 182, power_w: 310, intensity: 'active',
  pace_s_per_km: 255, stride_m: 1.3, step: 'work', target_s_per_km: 255, ...over,
})

describe('RepCapsules', () => {
  it('draws each rep against its target: on it green, faster blue, slower amber; rests as dots', () => {
    const laps = [
      lap({ start_s: 0, step: 'easy', target_s_per_km: null, pace_s_per_km: 360 }),
      lap({ start_s: 720, pace_s_per_km: 252 }),
      lap({ start_s: 912, step: 'rest', pace_s_per_km: null, target_s_per_km: null }),
      lap({ start_s: 1002, pace_s_per_km: 244 }),
      lap({ start_s: 1194, pace_s_per_km: 266 }),
    ]
    const { container } = render(<RepCapsules laps={laps} />)
    expect(screen.getByRole('img', { name: '2 of 3 reps on target or faster' })).toBeInTheDocument()
    expect(screen.getByText(/2 of 3 reps on target or faster · target 4:15 \/km/)).toBeInTheDocument()
    const fills = [...container.querySelectorAll('linearGradient stop:first-child')].map((s) => s.getAttribute('stop-color'))
    expect(fills).toEqual(['var(--color-up)', 'var(--color-data-blue)', 'var(--color-warn)'])
  })

  it('needs two reps with a target', () => {
    const { container } = render(<RepCapsules laps={[lap({})]} />)
    expect(container).toBeEmptyDOMElement()
  })
})
