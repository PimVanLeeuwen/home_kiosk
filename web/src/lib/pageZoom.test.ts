import { clampScale, fitted, MAX_SCALE, partAt, scrollFor, startScale } from './pageZoom'

const phone = { width: 390, height: 780 }
const sheet = { width: 700, height: 440 }

describe('page zoom', () => {
  it('fits the whole page on the screen at scale 1', () => {
    expect(fitted(sheet, phone).width).toBeCloseTo(390)
    expect(fitted({ width: 210, height: 297 }, { width: 1400, height: 800 }).height).toBeCloseTo(800)
  })

  it('opens filling the screen both ways, never absurdly large', () => {
    expect(fitted(sheet, phone).height * startScale(sheet, phone)).toBeCloseTo(780)
    expect(startScale(phone, phone)).toBe(1)
    expect(startScale({ width: 2000, height: 100 }, phone)).toBe(4)
  })

  it('keeps the zoom between the whole page and its most', () => {
    expect([clampScale(0.2), clampScale(3), clampScale(99)]).toEqual([1, 3, MAX_SCALE])
  })

  it('keeps what is under the fingers in place', () => {
    const part = partAt(100, 200, 390, 1000) // 300 of 1000 along
    expect(part).toBeCloseTo(0.3)
    expect(scrollFor(part, 200, 390, 2000)).toBeCloseTo(400) // 600 of 2000, again at 200
    // A page smaller than the screen sits in the middle and does not scroll.
    expect(partAt(0, 195, 390, 200)).toBeCloseTo(0.5)
    expect(scrollFor(0.5, 195, 390, 200)).toBe(0)
  })
})
