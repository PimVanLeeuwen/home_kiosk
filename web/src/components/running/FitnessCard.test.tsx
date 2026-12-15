import { render, screen } from '@testing-library/react'
import type { Trend } from '../../lib/running'
import { FitnessCard } from './FitnessCard'

const TREND: Trend = {
  since: '2026-06-22',
  vo2max: [['2026-11-02', 49.6], ['2026-11-30', 51.2], ['2026-12-14', 52.4]],
  threshold: [['2026-12-14', 268]],
  easy: { bpm: 140, weeks: [['2026-07-06', 348, 2], ['2026-10-05', 340, 1], ['2026-12-14', 331, 2]] },
}

describe('FitnessCard', () => {
  it('draws VO2max and easy pace at one heart rate over half a year, with the threshold pace', () => {
    render(<FitnessCard trend={TREND} />)
    const card = screen.getByRole('region', { name: 'Fitness' })
    expect(card).toHaveTextContent('since June')
    expect(screen.getByRole('img', { name: 'VO2max by week, 49,6 to 52,4' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Easy pace at 140 bpm by week, 5:48 to 5:31 a km' })).toBeInTheDocument()
    expect(card).toHaveTextContent('VO2max 49,6 to 52,4')
    expect(card).toHaveTextContent('Threshold pace 4:28 /km · easy pace at 140 bpm 5:31')
  })

  it('shows easy pace alone before COROS has given figures, and nothing without a trend', () => {
    const { rerender } = render(<FitnessCard trend={{ ...TREND, vo2max: [], threshold: [] }} />)
    expect(screen.queryByText(/VO2max/)).not.toBeInTheDocument()
    expect(screen.getByRole('img', { name: /^Easy pace at 140 bpm/ })).toBeInTheDocument()
    expect(screen.queryByText(/Threshold/)).not.toBeInTheDocument()
    rerender(<FitnessCard trend={null} />)
    expect(screen.queryByRole('region', { name: 'Fitness' })).not.toBeInTheDocument()
  })
})
