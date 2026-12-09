import { expect, test } from '@playwright/test'
import { Shell } from './shell'

const DRAFT = {
  id: 2, number: '2027-02', issued: '2027-07-01', period: { year: 2027, quarter: 2 },
  costs: [{ description: 'Hosting server, april t/m juni', cents: 2178 }],
  fee: { description: 'Beheer, onderhoud en kleine inhoudelijke wijzigingen', cents: 15000 },
  status: 'draft', sent_on: null, paid_on: null, costs_cents: 2178, total_cents: 17178,
  paperless: null, paperless_problem: null, paperless_link: null,
}
const SENT = {
  ...DRAFT, id: 1, number: '2027-01', issued: '2027-04-01', period: { year: 2027, quarter: 1 },
  costs: [...DRAFT.costs, { description: 'Domeinnaam, jaarregistratie 2027', cents: 1149 }],
  status: 'sent', sent_on: '2027-04-02', costs_cents: 3327, total_cents: 18327,
  paperless: 'filed', paperless_link: 'https://paperless.example/documents/42/details',
}
const NEXT = { issued: '2027-10-01', period: { year: 2027, quarter: 3 }, costs: DRAFT.costs, fee: DRAFT.fee }
let seq = 0
const answer = (invoices: unknown[]) => ({
  // Every answer is newer than the last, as the hub's are.
  as_of: new Date(Date.now() + ++seq).toISOString(), stale: false, ready: true, invoices,
})

test('Invoices drafts the next quarter and marks a sent one paid', async ({ page, isMobile }) => {
  let sent: Record<string, unknown> | undefined
  let list: unknown[] = [SENT]
  await page.route('**/api/invoices', (route) => {
    if (route.request().method() === 'POST') {
      sent = route.request().postDataJSON()
      list = [DRAFT, SENT]
    }
    return route.fulfill({ json: answer(list) })
  })
  await page.route('**/api/invoices/next', (route) => route.fulfill({ json: NEXT }))
  await page.route('**/api/invoices/1/paid', (route) => {
    list = [DRAFT, { ...SENT, status: 'paid', paid_on: '2027-04-20' }]
    return route.fulfill({ json: answer(list) })
  })

  await page.goto('/')
  await new Shell(page).open('Money', 'Invoices', isMobile)
  await expect(page).toHaveURL('/money/invoices')
  await expect(page.getByRole('heading', { level: 1, name: 'Invoices' })).toBeVisible()
  await expect(page.getByText('1 awaiting payment')).toBeVisible()
  await expect(page.getByRole('link', { name: 'In Paperless ↗' })).toHaveAttribute('href', /documents\/42/)

  const form = page.getByRole('form', { name: 'New invoice' })
  await expect(form.getByLabel('Cost 1 amount')).toHaveValue('21,78')
  await form.getByLabel('Fee amount').fill('175')
  await expect(form.getByTestId('invoice-total')).toHaveText('€ 196,78')
  await form.getByRole('button', { name: 'Save draft' }).click()
  await expect(page.getByText('2027-02', { exact: true })).toBeVisible()
  expect(sent).toMatchObject({ period: { year: 2027, quarter: 3 }, fee: { cents: 17500 } })

  const markPaid = isMobile
    ? async () => {
        // Scrolled there first: the menu closes on scroll, and saving left the page at the form.
        const actions = page.getByRole('button', { name: 'Actions for 2027-01' })
        await actions.scrollIntoViewIfNeeded()
        await page.waitForFunction(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done(true)))))
        await actions.click()
        await page.getByRole('menuitem', { name: 'Mark 2027-01 paid' }).click()
      }
    : () => page.getByRole('button', { name: 'Mark 2027-01 paid' }).click()
  await markPaid()
  const ask = page.getByRole('group', { name: 'Mark 2027-01 paid' })
  await ask.getByLabel('Paid on').fill('2027-04-20')
  await ask.getByRole('button', { name: 'Mark paid' }).click()
  await expect(page.getByText('Paid 20 Apr 2027')).toBeVisible()
})

test('Settings, Invoices saves who sends and who pays', async ({ page }) => {
  const blank = {
    sender_name: '', sender_address: '', sender_email: '', iban: '', client_name: '', client_address: '',
    client_reference: '', fee_description: 'Beheer', fee_cents: 0, term_days: 30, ready: false,
  }
  let saved: Record<string, unknown> | undefined
  await page.route('**/api/settings/invoices', (route) => {
    if (route.request().method() === 'PUT') {
      saved = route.request().postDataJSON()
      return route.fulfill({ json: { ...saved, iban: 'NL91ABNA0417164300', ready: true } })
    }
    return route.fulfill({ json: blank })
  })

  await page.goto('/settings/invoices')
  const form = page.getByRole('form', { name: 'Invoice settings' })
  await expect(form.getByText('Not ready')).toBeVisible()
  await form.getByRole('group', { name: 'You' }).getByLabel('Name').fill('Voorbeeld Afzender')
  await form.getByLabel('IBAN').fill('NL91 ABNA 0417 1643 00')
  await form.getByRole('group', { name: 'Client' }).getByLabel('Name').fill('Voorbeeld Vereniging')
  await form.getByRole('button', { name: 'Save' }).click()
  await expect(form.getByText('Ready to send')).toBeVisible()
  expect(saved).toMatchObject({ sender_name: 'Voorbeeld Afzender', client_name: 'Voorbeeld Vereniging', term_days: 30 })
})

test('the invoice form fits the phone screen', async ({ page, isMobile }) => {
  test.skip(!isMobile, 'the phone layout')
  await page.route('**/api/invoices', (route) => route.fulfill({ json: answer([SENT]) }))
  await page.route('**/api/invoices/next', (route) => route.fulfill({ json: NEXT }))
  await page.goto('/money/invoices')
  const form = page.getByRole('form', { name: 'New invoice' })
  await expect(form).toBeVisible()

  const width = page.viewportSize()!.width
  for (const field of await form.locator('input, button').all()) {
    const box = await field.boundingBox()
    if (box) expect(box.x + box.width, (await field.getAttribute('aria-label')) ?? '').toBeLessThanOrEqual(width)
  }
})
