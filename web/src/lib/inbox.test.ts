import { filesProblem, itemTitle, MAX_BYTES, submission, waitingText, type InboxItem } from './inbox'

const file = (name: string, bytes: number | string, type = 'application/pdf') =>
  new File([typeof bytes === 'string' ? bytes : new Uint8Array(bytes)], name, { type })

const item = (over: Partial<InboxItem>): InboxItem => ({ id: 1, note: null, created: '2026-12-03T09:00:00Z', files: [], ...over })

describe('inbox', () => {
  it('checks the count and size of an item before sending', () => {
    expect(filesProblem([file('a.pdf', 10)])).toBeUndefined()
    expect(filesProblem(Array.from({ length: 11 }, (_, i) => file(`${i}.pdf`, 1)))).toBe('At most 10 files in one item.')
    expect(filesProblem([file('big.pdf', 0)])).toBe('One of the files is empty.')
    const big = file('big.pdf', 1)
    Object.defineProperty(big, 'size', { value: MAX_BYTES + 1 })
    expect(filesProblem([big])).toBe('At most 25 MB in one item.')
  })

  it('sends the note trimmed and each file as base64', async () => {
    expect(await submission('  BHV certificate ', [file('bhv.pdf', '%PDF-1.7')])).toEqual({
      note: 'BHV certificate',
      files: [{ name: 'bhv.pdf', data: btoa('%PDF-1.7') }],
    })
    expect(await submission('   ', [])).toEqual({ note: null, files: [] })
  })

  it('names an item by its note, else its first file', () => {
    expect(itemTitle(item({ note: 'BHV certificate\nvalid two years' }))).toBe('BHV certificate')
    expect(itemTitle(item({ files: [{ n: 1, name: 'scan.jpg', type: 'image/jpeg', size: 5 }] }))).toBe('scan.jpg')
    expect(waitingText(0)).toBe('Empty')
    expect(waitingText(1)).toBe('1 waiting')
    expect(waitingText(3)).toBe('3 waiting')
  })
})
