import { game } from '../test/gameFixtures'
import { draftOf, draftProblem, manualProblem, preview, submission } from './gameForm'

const good = draftOf(game())
const pdf = (size = 4, name = 'rules.pdf', type = 'application/pdf') => {
  const file = new File(['%PDF'], name, { type })
  Object.defineProperty(file, 'size', { value: size })
  return file
}

describe('the game form', () => {
  it('starts from the game, or from two to four players', () => {
    expect(good).toEqual({ name: 'Risk Express', min: '2', max: '6', minutes: '20', colour: 'orange' })
    expect(draftOf()).toEqual({ name: '', min: '2', max: '4', minutes: '', colour: 'orange' })
  })

  it.each([
    [{ name: '  ' }, 'Give the game a name.'],
    [{ min: '' }, 'Players are whole numbers from 1 to 99.'],
    [{ max: '2.5' }, 'Players are whole numbers from 1 to 99.'],
    [{ min: '7' }, 'The most players cannot be fewer than the least.'],
    [{ minutes: '0' }, 'The playing time is in whole minutes, at most 999.'],
    [{ minutes: '' }, undefined],
    [{}, undefined],
  ])('checks %o', (change, problem) => {
    expect(draftProblem({ ...good, ...change })).toBe(problem)
  })

  it('takes a PDF of at most 25 MB', () => {
    expect(manualProblem(pdf())).toBeUndefined()
    expect(manualProblem(pdf(4, 'RULES.PDF', ''))).toBeUndefined() // some pickers give no type
    expect(manualProblem(pdf(4, 'rules.jpg', 'image/jpeg'))).toBe('The manual has to be a PDF.')
    expect(manualProblem(pdf(0))).toBe('This PDF is empty.')
    expect(manualProblem(pdf(26 * 1024 * 1024))).toBe('At most 25 MB for a manual.')
  })

  it('previews a half-filled form without nonsense', () => {
    expect(preview({ ...good, name: '', min: '4', max: '', minutes: 'x' }, false)).toMatchObject({
      name: 'Name', min_players: 4, max_players: 4, minutes: null, hasManual: false,
    })
  })

  it('sends the manual only when there is a new one', async () => {
    const body = await submission({ ...good, name: ' Risk ', minutes: '' })
    expect(body).toEqual({ name: 'Risk', min_players: 2, max_players: 6, minutes: null, colour: 'orange' })
    expect(await submission(good, pdf())).toMatchObject({ manual: btoa('%PDF') })
  })
})
