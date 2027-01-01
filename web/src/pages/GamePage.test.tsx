import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { vi } from 'vitest'
import { game, GAMES } from '../test/gameFixtures'
import { renderRoute } from '../test/renderRoute'
import { failWith, stubApi } from '../test/stubApi'

const path = '/api/games/risk-express'
const setup = (over = {}, query = '', more = {}) => {
  const fetchMock = stubApi({ [path]: { as_of: GAMES.as_of, stale: false, game: game(over) }, '/api/games': GAMES, ...more })
  return { fetchMock, ...renderRoute(`/home/games/risk-express${query}`) }
}

describe('GamePage', () => {
  it('shows the case front, the PDF and every page of the manual', async () => {
    setup()
    expect(await screen.findByRole('heading', { level: 1, name: 'Risk Express' })).toBeInTheDocument()
    expect(document.title).toBe('Risk Express · Home hub')
    expect(screen.getByText('2 to 6 players')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open PDF' })).toHaveAttribute('href', `${path}/manual.pdf?v=abc123`)
    expect(screen.getByRole('link', { name: 'Edit' })).toHaveAttribute('href', '/home/games/risk-express/edit')
    const manual = within(screen.getByRole('list', { name: 'Manual' }))
    expect(manual.getByText('Page 2 of 2')).toBeInTheDocument()
    expect(manual.getAllByRole('button').map((b) => b.querySelector('img')?.getAttribute('src'))).toEqual([
      `${path}/pages/1/page?v=abc123`, `${path}/pages/2/page?v=abc123`,
    ])
    expect(within(screen.getByRole('navigation', { name: 'Pages' })).getAllByRole('button')).toHaveLength(2)
    // jsdom cannot share files, as most browsers.
    expect(screen.queryByRole('button', { name: 'Share PDF' })).toBeNull()
  })

  it('points to the PDF when a page cannot be drawn', async () => {
    setup()
    const page = await screen.findByRole('button', { name: 'Zoom in on page 1' })
    fireEvent.error(page.querySelector('img')!)
    expect(page).toHaveTextContent('This page cannot be shown. Open the PDF instead.')
  })

  it('opens a page full screen, turns and zooms it, and goes back to the page', async () => {
    const { router } = setup()
    fireEvent.click(await screen.findByRole('button', { name: 'Zoom in on page 1' }))
    let dialog = within(screen.getByRole('dialog', { name: 'Page 1 of 2' }))
    expect(router.state.location.search).toBe('?page=1')
    expect(dialog.getByRole('img')).toHaveAttribute('src', `${path}/pages/1/zoom?v=abc123`)
    expect(dialog.getByRole('button', { name: 'Previous page' })).toBeDisabled()

    fireEvent.click(dialog.getByRole('button', { name: 'Next page' }))
    dialog = within(screen.getByRole('dialog', { name: 'Page 2 of 2' }))
    const width = () => parseFloat(dialog.getByRole('img').style.width)
    const before = width()
    fireEvent.click(dialog.getByRole('button', { name: 'Zoom in' }))
    expect(width()).toBeCloseTo(before * 1.5)
    for (let i = 0; i < 9; i++) fireEvent.click(dialog.getByRole('button', { name: 'Zoom out' }))
    expect(dialog.getByRole('button', { name: 'Zoom out' })).toBeDisabled()

    fireEvent.click(dialog.getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(screen.queryByRole('dialog', { name: /^Page/ })).toBeNull())
    expect(router.state.location.search).toBe('')
  })

  it('zooms on two taps in the same place, and back out on two more', async () => {
    setup({}, '?page=1')
    const view = await screen.findByRole('region', { name: 'The page, zoomed in' })
    const img = () => parseFloat(within(view).getByRole('img').style.width)
    for (let i = 0; i < 9; i++) fireEvent.click(screen.getByRole('button', { name: 'Zoom out' }))
    const whole = img()
    fireEvent.click(view, { clientX: 50, clientY: 50 })
    expect(img()).toBe(whole)
    fireEvent.click(view, { clientX: 52, clientY: 50 })
    expect(img()).toBeGreaterThan(whole * 2)
    fireEvent.click(view, { clientX: 50, clientY: 50 })
    fireEvent.click(view, { clientX: 50, clientY: 50 })
    expect(img()).toBe(whole)
  })

  it('leaves out a page that is not there', async () => {
    setup({}, '?page=9')
    expect(await screen.findByRole('heading', { level: 1 })).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: /^Page/ })).toBeNull()
  })

  it('offers to add the manual when there is none', async () => {
    setup({ manual: null })
    expect(await screen.findByText('No manual yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Add the manual' })).toHaveAttribute('href', '/home/games/risk-express/edit')
    expect(screen.queryByRole('link', { name: 'Open PDF' })).toBeNull()
  })

  it('says when the game is gone, the hub is down, or the answer is an old one', async () => {
    const gone = setup({}, '', { [path]: failWith(404, { detail: 'No such game.' }) })
    expect(await screen.findByText('It may have been deleted.')).toBeInTheDocument()
    gone.unmount()
    const down = setup({}, '', { [path]: failWith(503, {}) })
    expect(await screen.findByRole('button', { name: 'Try again' })).toBeInTheDocument()
    down.unmount()
    setup({}, '', { [path]: { stale: true, game: game() } })
    expect(await screen.findByText(/pages may be missing/)).toBeInTheDocument()
  })
})

describe('sharing the PDF', () => {
  const sharing = (share: () => Promise<void>) => {
    Object.defineProperties(navigator, {
      canShare: { value: () => true, configurable: true },
      share: { value: share, configurable: true },
    })
    return setup({ name: 'Risk/Express' }, '', { [`${path}/manual.pdf?v=abc123`]: {} })
  }
  afterEach(() => {
    Reflect.deleteProperty(navigator, 'canShare')
    Reflect.deleteProperty(navigator, 'share')
  })
  const named = (name: string) => Object.assign(new Error(name), { name })

  it('hands the file to the share sheet under the name of the game', async () => {
    const share = vi.fn().mockResolvedValue(undefined)
    sharing(share)
    fireEvent.click(await screen.findByRole('button', { name: 'Share PDF' }))
    await waitFor(() => expect(share).toHaveBeenCalled())
    const [file] = (share.mock.calls[0][0] as { files: File[] }).files
    expect([file.name, file.type]).toEqual(['Risk Express.pdf', 'application/pdf'])
  })

  it('asks for one more tap when loading took too long for the browser', async () => {
    const share = vi.fn().mockRejectedValueOnce(named('NotAllowedError')).mockResolvedValue(undefined)
    const { fetchMock } = sharing(share)
    fireEvent.click(await screen.findByRole('button', { name: 'Share PDF' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Tap to share' }))
    expect(await screen.findByRole('button', { name: 'Share PDF' })).toBeEnabled()
    expect(fetchMock.mock.calls.filter(([url]) => String(url).includes('manual.pdf'))).toHaveLength(1)
  })

  it('says nothing when the sheet is closed, and something when it fails', async () => {
    const share = vi.fn().mockRejectedValueOnce(named('AbortError')).mockRejectedValue(named('DataError'))
    sharing(share)
    fireEvent.click(await screen.findByRole('button', { name: 'Share PDF' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Share PDF' })).toBeEnabled())
    expect(screen.queryByRole('alert')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Share PDF' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Open it instead')
  })
})
