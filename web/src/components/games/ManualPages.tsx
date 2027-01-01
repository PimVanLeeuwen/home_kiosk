import { useEffect, useRef, useState, type MouseEvent } from 'react'
import { cn } from '../../lib/cn'
import { pageUrl, type Game, type GameManual } from '../../lib/games'

interface Props {
  game: Pick<Game, 'id'>
  manual: GameManual
}

const anchor = (n: number) => `manual-page-${n}`

/** A page's picture at its own shape, so nothing jumps as it comes in; a page that cannot be drawn says so. */
function Picture({ game, manual, n, className }: Props & { n: number; className?: string }) {
  const [failed, setFailed] = useState(false)
  const { width, height } = manual.pages[n - 1]
  if (failed) {
    return (
      <span style={{ aspectRatio: `${width} / ${height}` }} className={cn('grid w-full place-items-center bg-raised p-3 text-center text-small text-muted', className)}>
        This page cannot be shown. Open the PDF instead.
      </span>
    )
  }
  return (
    <img
      src={pageUrl(game, manual, n)}
      alt=""
      loading="lazy"
      onError={() => setFailed(true)}
      style={{ aspectRatio: `${width} / ${height}` }}
      className={cn('block w-full bg-white', className)}
    />
  )
}

interface PagesProps extends Props {
  /** Opens a page full screen, on the part of it (0 to 1 across and down) that was tapped. */
  onZoom: (n: number, at: [number, number]) => void
}

/** The manual, one page under another. */
export function ManualPages({ game, manual, onZoom }: PagesProps) {
  function open(e: MouseEvent<HTMLButtonElement>, n: number) {
    const box = e.currentTarget.getBoundingClientRect()
    // From the keyboard there is no place: start at the top left, where reading does.
    const at: [number, number] = e.detail && box.width ? [(e.clientX - box.left) / box.width, (e.clientY - box.top) / box.height] : [0, 0]
    onZoom(n, at)
  }
  const count = manual.pages.length
  return (
    <ol aria-label="Manual" className="grid gap-4">
      {manual.pages.map((_, i) => (
        <li key={i} id={anchor(i + 1)} className="scroll-mt-4">
          <p className="mx-0.5 mb-1.5 flex justify-between text-small text-faint">
            <span>
              Page {i + 1} of {count}
            </span>
            {i === 0 && <span aria-hidden="true">Tap to zoom</span>}
          </p>
          <button
            type="button"
            aria-label={`Zoom in on page ${i + 1}`}
            onClick={(e) => open(e, i + 1)}
            className="block w-full cursor-zoom-in overflow-hidden rounded-tile border border-line-soft"
          >
            <Picture game={game} manual={manual} n={i + 1} />
          </button>
        </li>
      ))}
    </ol>
  )
}

/** The page being read: the one under a line a third down the screen, and a way to jump to another. */
function usePageInView(count: number) {
  const [current, setCurrent] = useState(1)
  // Near the end of the manual a page cannot reach that line, so there the page jumped to counts.
  const jumped = useRef<number | null>(null)
  useEffect(() => {
    // The app's page area scrolls, not the window (see Layout).
    const area = document.getElementById(anchor(1))?.closest('main')
    if (!area) return
    function read() {
      const { scrollTop, scrollHeight, clientHeight } = area!
      const atEnd = scrollTop > 0 && scrollTop + clientHeight >= scrollHeight - 2
      if (atEnd) return setCurrent(jumped.current ?? count)
      jumped.current = null
      const line = area!.getBoundingClientRect().top + clientHeight / 3
      let n = 1
      while (n < count && (document.getElementById(anchor(n + 1))?.getBoundingClientRect().top ?? Infinity) <= line) n++
      setCurrent(n)
    }
    area.addEventListener('scroll', read, { passive: true })
    return () => area.removeEventListener('scroll', read)
  }, [count])
  function jump(n: number) {
    jumped.current = n
    setCurrent(n)
    document.getElementById(anchor(n))?.scrollIntoView({ block: 'start' })
  }
  return { current, jump }
}

/** Small pages to jump to, beside the manual on a wide screen; the one being read is marked. */
export function PageThumbs({ game, manual }: Props) {
  const { current, jump } = usePageInView(manual.pages.length)
  const list = useRef<HTMLOListElement>(null)
  // A long manual's thumbs scroll along, without moving the page itself.
  useEffect(() => {
    const box = list.current
    const thumb = box?.children[current - 1] as HTMLElement | undefined
    if (box && thumb) box.scrollTop = thumb.offsetTop - box.clientHeight / 2 + thumb.offsetHeight / 2
  }, [current])
  return (
    <nav aria-label="Pages">
      <ol ref={list} className="relative grid max-h-[55dvh] grid-cols-2 items-end gap-2.5 overflow-y-auto p-1">
        {manual.pages.map((_, i) => (
          <li key={i}>
            <button
              type="button"
              aria-label={`Go to page ${i + 1}`}
              aria-current={current === i + 1 ? 'true' : undefined}
              onClick={() => jump(i + 1)}
              className="group block w-full text-label text-faint aria-current:text-fg"
            >
              <span className="mb-1 block overflow-hidden rounded-tag border border-line-soft outline-offset-1 outline-accent-line group-aria-current:outline-2">
                <Picture game={game} manual={manual} n={i + 1} />
              </span>
              {i + 1}
            </button>
          </li>
        ))}
      </ol>
    </nav>
  )
}
