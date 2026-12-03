/**
 * The inbox (plan.md M39): anything worth keeping, dropped here and filed later by Claude on
 * the Mac (the files to Paperless, a note into Obsidian). The hub (app/inbox.py) checks every
 * file's type from its bytes; the page checks the count and size first, to say so sooner.
 */

export interface InboxFile {
  n: number
  name: string
  type: string
  size: number
}

export interface InboxItem {
  id: number
  note: string | null
  created: string
  files: InboxFile[]
}

/** `/api/inbox`; a submit's answer also carries the new item's id. */
export interface Inbox {
  as_of: string
  stale: boolean
  waiting: number
  items: InboxItem[]
  added?: number
}

export const MAX_FILES = 10
export const MAX_BYTES = 25 * 1024 * 1024
export const MAX_NOTE = 2000
/** What the file picker offers. HEIC is left out so an iPhone hands over a JPEG. */
export const ACCEPT = 'application/pdf,image/jpeg,image/png,image/webp'
/** How many items the Home card lists before "and N more". */
export const CARD_ITEMS = 3

export const fileUrl = (item: number, n: number) => `/api/inbox/${item}/files/${n}`

/** Pictures the browser can show as a thumbnail (HEIC it mostly cannot). */
export const isPicture = (type: string) => ['image/jpeg', 'image/png', 'image/webp'].includes(type)

/** What an item is called in a list: its note's first line, or its first file's name. */
export const itemTitle = (item: InboxItem) => item.note?.split('\n')[0] || item.files[0]?.name || 'Item'

export const waitingText = (n: number) => (n === 0 ? 'Empty' : n === 1 ? '1 waiting' : `${n} waiting`)

/** Why these files cannot go in one item, or undefined when they can. */
export function filesProblem(files: readonly File[]): string | undefined {
  if (files.length > MAX_FILES) return `At most ${MAX_FILES} files in one item.`
  const total = files.reduce((sum, f) => sum + f.size, 0)
  if (total > MAX_BYTES) return `At most ${MAX_BYTES / (1024 * 1024)} MB in one item.`
  if (files.some((f) => f.size === 0)) return 'One of the files is empty.'
  return undefined
}

/** A file's bytes as base64, as the hub's JSON submit takes them. */
export function toBase64(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(reader.error ?? new Error('The file could not be read.'))
    reader.onload = () => {
      const url = String(reader.result)
      resolve(url.slice(url.indexOf(',') + 1))
    }
    reader.readAsDataURL(file)
  })
}

/** What the page sends for one item. */
export async function submission(note: string, files: readonly File[]) {
  return {
    note: note.trim() || null,
    files: await Promise.all(files.map(async (f) => ({ name: f.name, data: await toBase64(f) }))),
  }
}
