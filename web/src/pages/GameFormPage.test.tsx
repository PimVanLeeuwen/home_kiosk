import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { game, GAMES } from '../test/gameFixtures'
import { renderRoute } from '../test/renderRoute'
import { failWith, sentBody, stubApi } from '../test/stubApi'

const one = { as_of: GAMES.as_of, stale: false, game: game() }
const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })
const save = () => fireEvent.click(screen.getByRole('button', { name: 'Save' }))
const pick = (file: File) => fireEvent.change(screen.getByLabelText(/^Manual/), { target: { files: [file] } })

describe('adding a game', () => {
  it('sends the details and the PDF, then opens the game', async () => {
    const fetchMock = stubApi({ '/api/games': GAMES, 'POST /api/games': game({ name: 'Tile game' }), '/api/games/risk-express': one })
    const { router } = renderRoute('/home/games')
    fireEvent.click(await screen.findByRole('link', { name: 'Add a game' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Add a game' })).toBeInTheDocument()
    type('Name', 'Tile game')
    type('Players from', '3')
    type('Players to', '5')
    type('Minutes', '45')
    fireEvent.click(screen.getByRole('radio', { name: 'yellow' }))
    pick(new File(['%PDF'], 'tiles.pdf', { type: 'application/pdf' }))
    // The case front follows along.
    const form = screen.getByRole('form', { name: 'Add a game' })
    expect(form.firstElementChild).toHaveTextContent('Tile game45 min3-5')
    expect(form.firstElementChild?.firstElementChild).toHaveStyle({ color: '#e3b94a' })
    expect(screen.getByText('tiles.pdf')).toBeInTheDocument()
    save()

    expect(await screen.findByText('Added "Tile game".')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/home/games/risk-express')
    expect(sentBody(fetchMock, 'POST', '/api/games')).toEqual({
      name: 'Tile game', min_players: 3, max_players: 5, minutes: 45, colour: 'yellow', manual: btoa('%PDF'),
    })
  })

  it('says what is missing before sending anything', () => {
    const fetchMock = stubApi({})
    renderRoute('/home/games/new')
    save()
    expect(screen.getByRole('alert')).toHaveTextContent('Give the game a name.')
    pick(new File(['x'], 'photo.jpg', { type: 'image/jpeg' }))
    expect(screen.getByRole('alert')).toHaveTextContent('The manual has to be a PDF.')
    expect(screen.getByText('Choose a PDF')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
  })

  it('keeps the form and says why the hub refused it', async () => {
    stubApi({ 'POST /api/games': failWith(422, { detail: 'The hub cannot read this PDF; it may be damaged.' }) })
    renderRoute('/home/games/new')
    type('Name', 'Tile game')
    save()
    expect(await screen.findByRole('alert')).toHaveTextContent('The hub cannot read this PDF')
    expect(screen.getByLabelText('Name')).toHaveValue('Tile game')
    expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
  })
})

describe('changing a game', () => {
  const path = '/api/games/risk-express'

  it('starts from the game and leaves its manual alone', async () => {
    const fetchMock = stubApi({ '/api/games': GAMES, [path]: one, [`PUT ${path}`]: game() })
    renderRoute('/home/games/risk-express/edit')
    expect(await screen.findByDisplayValue('Risk Express')).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'orange' })).toBeChecked()
    expect(screen.getByText('Replace the PDF')).toBeInTheDocument()
    type('Minutes', '30')
    save()
    expect(await screen.findByText('Saved "Risk Express".')).toBeInTheDocument()
    expect(sentBody(fetchMock, 'PUT', path)).toEqual({
      name: 'Risk Express', min_players: 2, max_players: 6, minutes: 30, colour: 'orange',
    })
  })

  it('deletes only after a second tap', async () => {
    const fetchMock = stubApi({ '/api/games': GAMES, [path]: one, [`DELETE ${path}`]: { deleted: 'risk-express' } })
    const deletes = () => fetchMock.mock.calls.filter(([, init]) => init?.method === 'DELETE').length
    renderRoute('/home/games/risk-express/edit')
    fireEvent.click(await screen.findByRole('button', { name: 'Delete game' }))
    fireEvent.click(screen.getByRole('button', { name: 'Keep it' }))
    expect(deletes()).toBe(0)
    fireEvent.click(screen.getByRole('button', { name: 'Delete game' }))
    fireEvent.click(within(screen.getByRole('group', { name: 'Delete for good?' })).getByRole('button', { name: 'Delete for good' }))
    await waitFor(() => expect(screen.getByText('Deleted "Risk Express".')).toBeInTheDocument())
    expect(deletes()).toBe(1)
  })

  it('says so when the game is gone or the hub is down', async () => {
    stubApi({ [path]: failWith(404, { detail: 'No such game.' }) })
    const { unmount } = renderRoute('/home/games/risk-express/edit')
    expect(await screen.findByText('It may have been deleted.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull()
    unmount()
    stubApi({ [path]: failWith(503, {}) })
    renderRoute('/home/games/risk-express/edit')
    expect(await screen.findByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})
