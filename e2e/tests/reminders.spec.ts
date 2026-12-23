import { expect, test } from '@playwright/test'

const today = (() => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
})()

const BINS = {
  id: 1, title: 'Bins out', start: today, at: '07:30', notify: 'evening', next: today,
  repeat: { kind: 'every', every: 2, unit: 'weeks', weekdays: [], day: 1, months: 1 },
}
const answer = (reminders: unknown[], done = false) => ({
  as_of: new Date().toISOString(), stale: false, today,
  due: [{ id: 1, title: 'Bins out', at: '07:30', done }], reminders,
})

test('Reminders adds one and ticks today\'s off; Home ticks them off too', async ({ page }) => {
  let sent: Record<string, unknown> | undefined
  await page.route('**/api/reminders', (route) => {
    if (route.request().method() === 'POST') {
      sent = route.request().postDataJSON()
      return route.fulfill({ json: answer([BINS, { ...BINS, id: 2, title: 'Water the plants', at: null, notify: 'at', repeat: { ...BINS.repeat, kind: 'weekly', weekdays: [0] } }]) })
    }
    return route.fulfill({ json: answer([BINS]) })
  })
  await page.route('**/api/reminders/1/done', (route) => route.fulfill({ json: answer([BINS], true) }))

  await page.goto('/now/reminders')
  await expect(page.getByRole('heading', { level: 1, name: 'Reminders' })).toBeVisible()
  await expect(page.getByText('Every 2 weeks · Message the evening before')).toBeVisible()

  const form = page.getByRole('form', { name: 'Add a reminder' })
  await form.getByLabel('Title').fill('Water the plants')
  await form.getByRole('radio', { name: 'Weekly' }).click()
  await form.getByRole('button', { name: 'Mon' }).click()
  await form.getByRole('button', { name: 'Add reminder' }).click()
  await expect(page.getByText('Every Mon · Message at 08:00')).toBeVisible()
  expect(sent).toMatchObject({ title: 'Water the plants', repeat: { kind: 'weekly', weekdays: [0] } })

  await page.getByRole('checkbox', { name: 'Bins out done' }).click()
  await expect(page.getByRole('checkbox', { name: 'Bins out done' })).toHaveAttribute('aria-checked', 'true')

  await page.goto('/')
  const tick = page.getByRole('region', { name: 'Your day' }).getByRole('checkbox', { name: 'Bins out done' })
  await expect(tick).toHaveAttribute('aria-checked', 'false')
  await tick.click()
  await expect(tick).toHaveAttribute('aria-checked', 'true')
})

test('a long reminder keeps its buttons on the phone screen', async ({ page, isMobile }) => {
  test.skip(!isMobile, 'the phone layout')
  const long = { ...BINS, title: 'Buy tickets for the high school reunion before they are sold out' }
  await page.route('**/api/reminders', (route) => route.fulfill({ json: answer([long]) }))
  await page.goto('/now/reminders')
  await expect(page.getByText(long.title).first()).toBeVisible()

  const width = page.viewportSize()!.width
  for (const button of await page.getByRole('main').getByRole('button').all()) {
    const box = await button.boundingBox()
    if (box) expect(box.x + box.width, await button.getAttribute('aria-label') ?? '').toBeLessThanOrEqual(width)
  }
})

test('Reminders shows whole titles on the phone, finished ones folded, and Change leads to the form', async ({ page, isMobile }) => {
  test.skip(!isMobile, 'the phone layout')
  const long = { ...BINS, title: 'Renew the first aid certificate before it runs out at the end of March' }
  const past = { ...BINS, id: 2, title: 'Buy tickets', next: null }
  await page.route('**/api/reminders', (route) => route.fulfill({ json: answer([long, past]) }))
  await page.goto('/now/reminders')

  const title = page.getByRole('region', { name: 'All reminders' }).getByText(long.title)
  await expect(title).toBeVisible()
  expect(await title.evaluate((el) => el.scrollWidth <= el.clientWidth && getComputedStyle(el).whiteSpace)).toBe('normal')
  await expect(page.getByText('Buy tickets')).toBeHidden()
  await page.getByText('Finished (1)').click()
  await expect(page.getByText('Buy tickets')).toBeVisible()

  await page.getByRole('button', { name: `Actions for ${long.title}` }).click()
  await page.getByRole('menuitem', { name: `Change ${long.title}` }).click()
  const field = page.getByRole('form', { name: 'Change the reminder' }).getByLabel('Title')
  await expect(field).toBeFocused()
  await expect(field).toBeInViewport()
  // The form fits its card, so going to the field never shifts it sideways.
  const card = page.getByRole('region', { name: 'Change the reminder' })
  expect(await card.evaluate((el) => [el.scrollWidth - el.clientWidth, el.scrollLeft])).toEqual([0, 0])
})
