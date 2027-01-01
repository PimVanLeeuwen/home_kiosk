import { fireEvent, screen, within } from '@testing-library/react'
import { GAMES } from '../test/gameFixtures'
import { renderRoute } from '../test/renderRoute'
import { failWith, stubApi } from '../test/stubApi'

function setup(reply: unknown = GAMES) {
  const fetchMock = stubApi({ '/api/games': reply })
  return { fetchMock, ...renderRoute('/home/games') }
}

const shown = () => within(screen.getByRole('list', { name: 'Games' })).getAllByRole('listitem')

describe('GamesPage', () => {
  it('shows every game as the front of its case', async () => {
    setup()

    expect(await screen.findByText('3 games')).toBeInTheDocument()
    expect(document.title).toBe('Games · Home hub')
    const [duel, risk, word] = shown()
    expect(duel).toHaveTextContent(/^Card duel22 players$/)
    expect(risk).toHaveTextContent(/^Risk Express20 min2-62 to 6 players$/)
    expect(word).toHaveTextContent('1 h 30 min · no manual yet')
    expect(within(risk).getByRole('link').firstElementChild).toHaveStyle({ color: '#f08a2c' })
  })

  it('filters on the players at the table and searches', async () => {
    setup()
    const players = within(await screen.findByRole('group', { name: 'Players' }))
    expect(players.getByRole('button', { name: 'Any' })).toHaveAttribute('aria-pressed', 'true')

    fireEvent.click(players.getByRole('button', { name: '6+' }))
    expect(players.getByRole('button', { name: '6+' })).toHaveAttribute('aria-pressed', 'true')
    expect(shown()).toHaveLength(2)
    fireEvent.change(screen.getByRole('searchbox', { name: 'Search games' }), { target: { value: 'duel' } })
    expect(screen.getByText('No games match.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Show all games' }))
    expect(shown()).toHaveLength(3)
  })

  it('says when there are no games yet', async () => {
    setup({ ...GAMES, count: 0, games: [] })

    expect(await screen.findByText('No games yet')).toBeInTheDocument()
    expect(screen.queryByRole('searchbox')).toBeNull()
    expect(screen.getByRole('link', { name: 'Add a game' })).toHaveAttribute('href', '/home/games/new')
  })

  it('says it is loading', () => {
    setup(() => new Promise(() => {}))
    expect(screen.getByText('Loading the games…')).toBeInTheDocument()
  })

  it('says so when the hub does not answer, and tries again', async () => {
    const { fetchMock } = setup(failWith(503, { detail: 'down' }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Games are not available right now')
    const before = fetchMock.mock.calls.filter(([url]) => url === '/api/games').length
    fireEvent.click(within(alert).getByRole('button', { name: 'Try again' }))
    expect(fetchMock.mock.calls.filter(([url]) => url === '/api/games')).toHaveLength(before + 1)
  })

  it('marks a list the phone kept from before as old', async () => {
    setup({ ...GAMES, stale: true })
    expect(await screen.findByText(/this is the list it had/)).toBeInTheDocument()
    expect(shown()).toHaveLength(3)
  })
})
