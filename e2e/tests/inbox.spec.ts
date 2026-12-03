import { expect, test } from '@playwright/test'

const created = new Date().toISOString()
// A 1 x 1 violet PNG, for the thumbnail.
const PIXEL = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mN4+P/+fwAJDAOcU1HvVAAAAABJRU5ErkJggg==', 'base64')
const BHV = {
  id: 7, note: 'BHV certificate\nvalid two years', created,
  files: [{ n: 1, name: 'bhv.pdf', type: 'application/pdf', size: 120_000 }, { n: 2, name: 'back.png', type: 'image/png', size: PIXEL.length }],
}
const BIKE = { id: 8, note: 'Frame number WTU123', created, files: [] }
let seq = 0
const answer = (items: unknown[], extra: Record<string, unknown> = {}) => ({
  // Every answer is newer than the last, as the hub's are.
  as_of: new Date(Date.now() + ++seq).toISOString(), stale: false, waiting: items.length, items, ...extra,
})

test('Inbox sends a file with a note, removes an item after asking; Home shows what waits', async ({ page }) => {
  let sent: { note: string | null; files: { name: string; data: string }[] } | undefined
  let waiting: unknown[] = [BHV]
  await page.route('**/api/inbox', (route) => {
    if (route.request().method() === 'POST') {
      sent = route.request().postDataJSON()
      waiting = [BIKE, BHV]
      return route.fulfill({ json: answer(waiting, { added: 8 }) })
    }
    return route.fulfill({ json: answer(waiting) })
  })
  await page.route('**/api/inbox/8', (route) => {
    waiting = [BHV]
    return route.fulfill({ json: answer(waiting) })
  })
  await page.route('**/api/inbox/*/files/*', (route) => route.fulfill({ body: PIXEL, contentType: 'image/png' }))

  await page.goto('/now/inbox')
  await expect(page.getByRole('heading', { level: 1, name: 'Inbox' })).toBeVisible()
  await expect(page.getByText('1 waiting')).toBeVisible()
  await expect(page.getByRole('link', { name: /back\.png/ }).locator('img')).toBeVisible()

  const form = page.getByRole('form', { name: 'Add to the inbox' })
  await form.getByLabel(/Files/).setInputFiles({ name: 'scan.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.7') })
  await expect(form.getByRole('list', { name: 'Chosen files' })).toContainText('scan.pdf')
  await form.getByLabel(/Note/).fill('Frame number WTU123')
  await form.getByRole('button', { name: 'Add to inbox' }).click()
  await expect(page.getByText('2 waiting')).toBeVisible()
  expect(sent).toEqual({ note: 'Frame number WTU123', files: [{ name: 'scan.pdf', data: Buffer.from('%PDF-1.7').toString('base64') }] })
  await expect(form.getByLabel(/Note/)).toHaveValue('')

  await page.getByRole('button', { name: 'Remove Frame number WTU123' }).click()
  await page.getByRole('group', { name: 'Remove for good?' }).getByRole('button', { name: 'Remove' }).click()
  await expect(page.getByText('1 waiting')).toBeVisible()

  await page.goto('/')
  const card = page.getByRole('region', { name: 'Inbox' })
  await expect(card).toContainText('BHV certificate')
  await expect(card).toContainText('2 files')
})

test('Home has no Inbox card while nothing waits', async ({ page }) => {
  await page.route('**/api/inbox', (route) => route.fulfill({ json: answer([]) }))
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Inbox' })).toHaveCount(0)
})

test('the Inbox keeps everything on the phone screen', async ({ page, isMobile }) => {
  test.skip(!isMobile, 'the phone layout')
  const long = { ...BHV, note: 'The BHV certificate from the course in November, with the back side photographed separately' }
  await page.route('**/api/inbox', (route) => route.fulfill({ json: answer([long]) }))
  await page.route('**/api/inbox/*/files/*', (route) => route.fulfill({ body: PIXEL, contentType: 'image/png' }))
  await page.goto('/now/inbox')
  await expect(page.getByText(/The BHV certificate/).first()).toBeVisible()

  const width = page.viewportSize()!.width
  for (const el of await page.getByRole('main').locator('button, a, input').all()) {
    const box = await el.boundingBox()
    if (box) expect(box.x + box.width, (await el.getAttribute('aria-label')) ?? (await el.textContent()) ?? '').toBeLessThanOrEqual(width)
  }
})
