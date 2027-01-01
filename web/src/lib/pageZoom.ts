/** The sums of a manual's page full screen (plan.md M42): how large, and where it is scrolled. */

export interface Size {
  width: number
  height: number
}

/** How far a page can be zoomed in, as a factor of the whole page on the screen. */
export const MAX_SCALE = 8
/** A page never opens larger than this, however narrow the screen. */
const MAX_START = 4

export const clampScale = (scale: number) => Math.min(MAX_SCALE, Math.max(1, scale))

/** The page at scale 1: all of it on the screen. */
export function fitted(page: Size, box: Size): Size {
  const factor = Math.min(box.width / page.width, box.height / page.height)
  return { width: page.width * factor, height: page.height * factor }
}

/** How a page opens: filling the screen both ways, so a wide fold-out can be read on a phone. */
export function startScale(page: Size, box: Size): number {
  const fit = fitted(page, box)
  return Math.min(MAX_START, Math.max(box.width / fit.width, box.height / fit.height))
}

/** The empty space before the page on one side, when it is smaller than the screen. */
const margin = (box: number, length: number) => Math.max(0, (box - length) / 2)

/** Which part of the page (0 to 1) is at this place on the screen. */
export const partAt = (scroll: number, at: number, box: number, length: number) =>
  Math.min(1, Math.max(0, (scroll + at - margin(box, length)) / length))

/** How far to scroll so that part of the page is at this place on the screen. */
export const scrollFor = (part: number, at: number, box: number, length: number) =>
  Math.max(0, margin(box, length) + part * length - at)
