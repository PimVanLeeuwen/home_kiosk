import { render, screen } from '@testing-library/react'
import type { Load } from '../../lib/running'
import { LoadCard } from './LoadCard'

const LOAD: Load = { ratio: 1.12, word: 'building', week: 320, weekly: 286, runs: 11, without_hr: 0, resting_hr: 48, max_hr: 189 }

describe('LoadCard', () => {
  it('draws fitness and fatigue over six weeks', () => {
    const fitness = Array.from({ length: 42 }, (_, i) => 20 + i / 4)
    const fatigue = Array.from({ length: 42 }, (_, i) => 18 + i / 2)
    render(<LoadCard load={{ ...LOAD, chart: { fitness, fatigue, day: fitness.map(() => 0) } }} />)
    const card = screen.getByRole('region', { name: 'Load' })
    expect(card).toHaveTextContent('six weeks')
    expect(screen.getByRole('img', { name: 'Fitness and fatigue over six weeks: fatigue above fitness today' })).toBeInTheDocument()
  })

  it('is left out without a chart', () => {
    const { container } = render(<LoadCard load={LOAD} />)
    expect(container).toBeEmptyDOMElement()
  })
})
