import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import type { LibraryView, ReplaceCandidate, Replacement } from '../lib/mediaLibrary'
import { replacementText } from '../lib/mediaLibrary'
import type { Media } from '../lib/types'
import { renderRoute } from '../test/renderRoute'
import { failWith, stubApi } from '../test/stubApi'

const at = (day: number, hour: number) => new Date(2026, 11, day, hour).toISOString()
const MEDIA: Media = { as_of: at(10, 20), stale: false, errors: {}, downloads: [], missing: [], missing_total: 0, upcoming: [] }
const WRONG = 'Harbour.Lights.S02E05.1080p.WEB.h264-WRONG'

const LIBRARY: LibraryView = {
  as_of: at(10, 20), stale: false,
  recent: [
    { episode_id: 301, series_id: 12, series: 'Harbour Lights', season: 2, episode: 5, title: 'The Breakwater', release: WRONG, imported_at: at(10, 18), poster: null },
    { episode_id: 302, series_id: 30, series: 'Northbound', season: 3, episode: 1, title: 'Thaw', release: 'Northbound.S03E01', imported_at: at(10, 12), poster: null },
  ],
  series: [
    { id: 12, title: 'Harbour Lights', year: 2024, seasons: [1, 2], poster: null },
    { id: 30, title: 'Northbound', year: null, seasons: [3], poster: null },
  ],
}
const CANDIDATE: ReplaceCandidate = {
  episode_id: 301, series_id: 12, series: 'Harbour Lights', season: 2, episode: 5, title: 'The Breakwater',
  release: WRONG, file_id: 9001, grab_id: 49, replacing: false,
}
const replacement = (over: Partial<Replacement> = {}): Replacement => ({
  id: 1, episode_id: 301, series_id: 12, series: 'Harbour Lights', season: 2, episode: 5, title: 'The Breakwater',
  release: WRONG, blocklisted: true, state: 'searching', progress_pct: null, new_release: null,
  started_at: at(10, 20), updated_at: at(10, 20), poster: null, ...over,
})

function show(replies: Record<string, unknown> = {}) {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 11, 10, 20, 0))
  const fetchMock = stubApi({
    '/api/media': MEDIA,
    '/api/media/library': LIBRARY,
    '/api/media/replacements': { as_of: at(10, 20), stale: false, replacements: [] },
    '/api/media/episodes/301': CANDIDATE,
    ...replies,
  })
  renderRoute('/house/media')
  return fetchMock
}

afterEach(() => vi.useRealTimers())

describe('Replacing a wrong episode', () => {
  it('lists what was added lately', async () => {
    show()
    const recent = await screen.findByRole('region', { name: 'Recently added' })
    expect(within(recent).getByText('Harbour Lights')).toBeInTheDocument()
    expect(recent).toHaveTextContent('The Breakwater · added 2 hours ago')
    expect(within(recent).getByRole('button', { name: 'Wrong episode: Northbound S3 E1' })).toBeInTheDocument()
    // Nothing being replaced: no Replacing card.
    expect(screen.queryByRole('region', { name: 'Replacing' })).not.toBeInTheDocument()
  })

  it('asks first, naming the release, and replaces only on Replace', async () => {
    let replacements: Replacement[] = []
    const fetchMock = show({
      '/api/media/replacements': () => ({ as_of: at(10, 20), stale: false, replacements }),
      'POST /api/media/episodes/301/replace': () => {
        replacements = [replacement()]
        return replacements[0]
      },
    })
    fireEvent.click(await screen.findByRole('button', { name: 'Wrong episode: Harbour Lights S2 E5' }))

    const ask = await screen.findByRole('group', { name: 'Replace Harbour Lights S2 E5' })
    expect(await within(ask).findByText(WRONG)).toBeInTheDocument()
    expect(ask).toHaveTextContent('Sonarr blocklists this release, so it never comes back.')
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)

    fireEvent.click(within(ask).getByRole('button', { name: 'Replace' }))
    const card = await screen.findByRole('region', { name: 'Replacing' })
    expect(card).toHaveTextContent('Looking for another')
    expect(card).toHaveTextContent('Blocklisted')
    expect(screen.queryByRole('group', { name: /Replace Harbour Lights/ })).not.toBeInTheDocument()
    await waitFor(() => expect(within(screen.getByRole('region', { name: 'Recently added' })).getByText('Replacing')).toBeInTheDocument())
  })

  it('Cancel closes the question without a change', async () => {
    const fetchMock = show()
    fireEvent.click(await screen.findByRole('button', { name: 'Wrong episode: Harbour Lights S2 E5' }))
    const ask = await screen.findByRole('group', { name: 'Replace Harbour Lights S2 E5' })
    fireEvent.click(within(ask).getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('group', { name: /Replace/ })).not.toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
  })

  it('warns when the release cannot be blocklisted', async () => {
    show({ '/api/media/episodes/301': { ...CANDIDATE, grab_id: null } })
    fireEvent.click(await screen.findByRole('button', { name: 'Wrong episode: Harbour Lights S2 E5' }))
    expect(await screen.findByText(/cannot be blocklisted and may come back/)).toBeInTheDocument()
  })

  it('shows why Sonarr refused, and keeps the question open', async () => {
    show({ 'POST /api/media/episodes/301/replace': failWith(502, { detail: 'Sonarr did not delete the file: HTTP 500.' }) })
    fireEvent.click(await screen.findByRole('button', { name: 'Wrong episode: Harbour Lights S2 E5' }))
    const ask = await screen.findByRole('group', { name: 'Replace Harbour Lights S2 E5' })
    fireEvent.click(await within(ask).findByRole('button', { name: 'Replace' }))
    expect(await within(ask).findByRole('alert')).toHaveTextContent('Sonarr did not delete the file: HTTP 500.')
    expect(within(ask).getByRole('button', { name: 'Replace' })).toBeEnabled()
  })

  it('an episode being replaced has a tag instead of the button', async () => {
    show({ '/api/media/replacements': { as_of: at(10, 20), stale: false, replacements: [replacement()] } })
    const recent = await screen.findByRole('region', { name: 'Recently added' })
    await waitFor(() => expect(within(recent).getByText('Replacing')).toBeInTheDocument())
    expect(within(recent).queryByRole('button', { name: 'Wrong episode: Harbour Lights S2 E5' })).not.toBeInTheDocument()
  })

  it('finds an older episode by series, season and episode', async () => {
    show({
      '/api/media/library/series/30/seasons/3': { as_of: at(10, 20), stale: false, episodes: [
        { id: 410, season: 3, episode: 1, title: 'Thaw', air_date: null },
        { id: 411, season: 3, episode: 2, title: 'Cold Front', air_date: null },
      ] },
      '/api/media/episodes/411': { ...CANDIDATE, episode_id: 411, series: 'Northbound', season: 3, episode: 2, title: 'Cold Front', release: 'Northbound.S03E02' },
    })
    const older = await screen.findByRole('region', { name: 'An older episode' })
    fireEvent.change(within(older).getByRole('combobox', { name: 'Series' }), { target: { value: '30' } })
    // One season: chosen at once.
    expect(within(older).getByRole('combobox', { name: 'Season' })).toHaveValue('3')
    const episode = await within(older).findByRole('combobox', { name: 'Episode' })
    fireEvent.change(episode, { target: { value: '411' } })
    const ask = await within(older).findByRole('group', { name: 'Replace Northbound S3 E2' })
    expect(await within(ask).findByText('Northbound.S03E02')).toBeInTheDocument()
  })

  it('a series with more seasons waits for the season', async () => {
    show()
    const older = await screen.findByRole('region', { name: 'An older episode' })
    fireEvent.change(within(older).getByRole('combobox', { name: 'Series' }), { target: { value: '12' } })
    const season = within(older).getByRole('combobox', { name: 'Season' })
    expect(season).toHaveValue('')
    expect(within(season).getAllByRole('option').map((o) => o.textContent)).toEqual(['Season…', 'Season 1', 'Season 2'])
    expect(within(older).queryByRole('combobox', { name: 'Episode' })).not.toBeInTheDocument()
  })

  it('follows a replacement while it downloads, and after', async () => {
    show({ '/api/media/replacements': { as_of: at(10, 20), stale: false, replacements: [
      replacement({ id: 2, state: 'downloading', progress_pct: 64, new_release: 'Harbour.Lights.S02E05.RIGHT' }),
      replacement({ id: 1, episode_id: 302, series: 'Northbound', season: 3, episode: 1, state: 'nothing_found', blocklisted: false }),
    ] } })
    const card = await screen.findByRole('region', { name: 'Replacing' })
    expect(within(card).getByRole('progressbar', { name: 'Replacement for Harbour Lights S2 E5' })).toHaveAttribute('aria-valuenow', '64')
    expect(card).toHaveTextContent('Harbour.Lights.S02E05.RIGHT')
    expect(card).toHaveTextContent('Nothing found yet')
    expect(card).toHaveTextContent('Not blocklisted: Sonarr had no grab for it')
    expect(card).toHaveTextContent('1 open')
  })

  it('leaves the library out when Sonarr is not set up', async () => {
    show({ '/api/media/library': failWith(503, { detail: 'no media_library data collected yet' }) })
    expect(await screen.findByRole('region', { name: 'Downloading' })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Recently added' })).not.toBeInTheDocument()
  })
})

describe('replacementText', () => {
  it('says where a replacement stands', () => {
    expect(replacementText({ state: 'searching', progress_pct: null })).toBe('Looking for another')
    expect(replacementText({ state: 'downloading', progress_pct: 0 })).toBe('Found one, waiting to download')
    expect(replacementText({ state: 'downloading', progress_pct: 41.6 })).toBe('Downloading, 42%')
    expect(replacementText({ state: 'imported', progress_pct: 100 })).toBe('Replaced')
    expect(replacementText({ state: 'nothing_found', progress_pct: null })).toBe('Nothing found yet')
  })
})
