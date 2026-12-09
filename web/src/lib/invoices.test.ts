import { amountText, deletable, euro, headerText, parseAmount, pdfPath, quarterText, statusText, todayIso, type Invoice } from './invoices'

const invoice = (over: Partial<Invoice>): Invoice => ({
  id: 1, number: '2027-01', issued: '2027-04-01', period: { year: 2027, quarter: 1 }, costs: [],
  fee: { description: 'Beheer', cents: 15000 }, status: 'draft', sent_on: null, paid_on: null,
  costs_cents: 0, total_cents: 15000, paperless: null, paperless_problem: null, paperless_link: null, ...over,
})

describe('invoices', () => {
  it('reads amounts the way they are typed', () => {
    expect(parseAmount('21,78')).toBe(2178)
    expect(parseAmount('€ 1.234,56')).toBe(123456)
    expect(parseAmount('1.234')).toBe(123400) // a thousands dot
    expect(parseAmount('21.78')).toBe(2178) // a decimal point
    expect(parseAmount('150')).toBe(15000)
    expect(parseAmount('0,5')).toBe(50)
    for (const bad of ['', 'abc', '1,234', '-5', '12,345', '1.23.4', '100000,01']) expect(parseAmount(bad)).toBeNull()
  })

  it('writes amounts in Dutch, and an empty field for nothing', () => {
    expect(euro(123456)).toBe('€\u00a01.234,56') // a space that keeps € with its amount
    expect(amountText(2178)).toBe('21,78')
    expect(amountText(0)).toBe('')
  })

  it('words the quarter, the state and the page header', () => {
    expect(quarterText({ year: 2027, quarter: 1 })).toBe('Q1 2027')
    expect(statusText(invoice({}))).toBe('Draft')
    expect(statusText(invoice({ status: 'sent', sent_on: '2027-04-02' }))).toBe('Sent 2 Apr 2027')
    expect(statusText(invoice({ status: 'paid', sent_on: '2027-04-02', paid_on: '2027-04-20' }))).toBe('Paid 20 Apr 2027')
    expect(headerText([])).toBe('None yet')
    expect(headerText([invoice({}), invoice({ id: 2 })])).toBe('2 drafts')
    expect(headerText([invoice({}), invoice({ id: 2, status: 'sent' })])).toBe('1 awaiting payment')
    expect(headerText([invoice({ status: 'paid' })])).toBe('All paid')
  })

  it('lets only the newest draft go', () => {
    const newest = invoice({ id: 2, number: '2027-02' })
    const older = invoice({ id: 1 })
    expect(deletable(newest, [newest, older])).toBe(true)
    expect(deletable(older, [newest, older])).toBe(false)
    expect(deletable({ ...newest, status: 'sent' }, [newest, older])).toBe(false)
  })

  it('has the PDF addresses and today', () => {
    expect(pdfPath(3)).toBe('/api/invoices/3/pdf')
    expect(pdfPath(3, true)).toBe('/api/invoices/3/pdf?download=true')
    expect(todayIso(new Date(2027, 0, 5, 23, 30))).toBe('2027-01-05')
  })
})
