import { render, screen } from '@testing-library/react'
import { RainBars } from './RainBars'
import { SunArc } from './SunArc'

const at = (minute: number) => new Date(2026, 9, 12, 10, minute).toISOString()

describe('RainBars', () => {
  it('draws a bar per five minutes, taller as the rain gets heavier', () => {
    const points = [0, 0.05, 0.4, 6].map((mm, i) => ({ at: at(i * 5), mm_per_hour: mm }))
    const { container } = render(<RainBars points={points} />)

    expect(screen.getByRole('img', { name: 'Rain from 10:10, up to 6,0 mm/h' })).toBeInTheDocument()
    const bars = [...container.querySelectorAll('rect')]
    expect(bars.map((b) => b.hasAttribute('data-wet'))).toEqual([false, false, true, true])
    const height = (b: Element) => Number(b.getAttribute('height'))
    expect(height(bars[3])).toBeGreaterThan(height(bars[2]))
    // Anything above 3 mm/h fills the bar.
    expect(height(bars[3])).toBe(36)
  })
})

describe('SunArc', () => {
  const rise = new Date(2026, 9, 12, 8, 0).toISOString()
  const set = new Date(2026, 9, 12, 19, 0).toISOString()

  it('puts the sun on the arc by day, highest at noon', () => {
    const { rerender } = render(<SunArc sunrise={rise} sunset={set} now={new Date(2026, 9, 12, 9, 0)} />)
    expect(screen.getByRole('img', { name: 'Sun up from 08:00 to 19:00' })).toBeInTheDocument()
    const early = Number(screen.getByTestId('sun').getAttribute('cy'))

    rerender(<SunArc sunrise={rise} sunset={set} now={new Date(2026, 9, 12, 13, 30)} />)
    expect(Number(screen.getByTestId('sun').getAttribute('cy'))).toBeLessThan(early)
  })

  it('has no sun at night', () => {
    const { rerender } = render(<SunArc sunrise={rise} sunset={set} now={new Date(2026, 9, 12, 6, 0)} />)
    expect(screen.getByRole('img', { name: 'Sunrise at 08:00' })).toBeInTheDocument()
    expect(screen.queryByTestId('sun')).toBeNull()

    rerender(<SunArc sunrise={rise} sunset={set} now={new Date(2026, 9, 12, 21, 0)} />)
    expect(screen.getByRole('img', { name: 'The sun set at 19:00' })).toBeInTheDocument()
  })
})
