import { render, screen } from '@testing-library/react'
import type { Fitness, Load } from '../../lib/running'
import { FitnessTiles } from './FitnessTiles'

const LOAD: Load = { ratio: 1.12, word: 'building', week: 320, weekly: 286, runs: 11, without_hr: 0, resting_hr: 48, max_hr: 189 }
const FITNESS: Fitness = { vo2max: 52.4, vo2max_change: 1.5, race: { name: 'half', seconds: 6450, change_s: -130 } }

describe('FitnessTiles', () => {
  it('shows the load, VO2max and the predicted race with their six-week change', () => {
    render(<FitnessTiles load={LOAD} fitness={FITNESS} />)
    const row = screen.getByRole('region', { name: 'Load and fitness' })
    expect(screen.getByRole('region', { name: 'Load' })).toHaveTextContent('1,12building')
    expect(screen.getByRole('region', { name: 'VO2max' })).toHaveTextContent('52,4+1,5 in 6 weeks')
    expect(screen.getByRole('region', { name: 'Half predicted' })).toHaveTextContent('1:47:302:10 faster in 6 weeks')
    expect(row).toBeInTheDocument()
  })

  it('says how many runs had no heart rate, and shows only what is in', () => {
    render(<FitnessTiles load={{ ...LOAD, ratio: 1.6, word: 'too much too soon', without_hr: 1 }} fitness={{ vo2max: 51, vo2max_change: null, race: null }} />)
    expect(screen.getByRole('region', { name: 'Load' })).toHaveTextContent('1,60too much too soon · 1 run without heart rate')
    expect(screen.getByRole('region', { name: 'VO2max' })).toHaveTextContent('51,0from COROS')
    expect(screen.queryByRole('region', { name: /predicted/ })).not.toBeInTheDocument()
  })

  it('is left out until COROS has given anything', () => {
    const { container } = render(<FitnessTiles load={null} fitness={null} />)
    expect(container).toBeEmptyDOMElement()
  })
})
