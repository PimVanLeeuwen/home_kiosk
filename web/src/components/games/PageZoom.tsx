import { ChevronLeft, ChevronRight, Minus, Plus, X, type LucideIcon } from 'lucide-react'
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type MouseEvent, type PointerEvent } from 'react'
import { pageUrl, type Game, type GameManual } from '../../lib/games'
import { clampScale, fitted, partAt, scrollFor, startScale } from '../../lib/pageZoom'
import { iconButtonClass } from '../ui/buttonStyles'

interface Props {
  game: Pick<Game, 'id'>
  manual: GameManual
  /** The page shown, from 1. */
  n: number
  /** The part of the page (0 to 1) to open on. */
  at: [number, number]
  onPage: (n: number) => void
  onClose: () => void
}

/** One page full screen (plan.md M42): drag to move, pinch or double-tap to zoom. */
export function PageZoom({ game, manual, n, at, onPage, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const count = manual.pages.length
  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal()
  }, [])

  const turn = (to: number) => to >= 1 && to <= count && onPage(to)
  function keys(e: KeyboardEvent) {
    if (e.key === 'PageDown') turn(n + 1)
    else if (e.key === 'PageUp') turn(n - 1)
    else return
    e.preventDefault()
  }

  return (
    <dialog
      ref={dialog}
      aria-label={`Page ${n} of ${count}`}
      onClose={onClose}
      onKeyDown={keys}
      className="m-0 h-dvh max-h-none w-screen max-w-none overflow-hidden border-0 bg-black p-0 text-fg"
    >
      {/* A new page starts again from its own size. */}
      <Zoomed
        key={n}
        page={manual.pages[n - 1]}
        src={pageUrl(game, manual, n, 'zoom')}
        small={pageUrl(game, manual, n)}
        at={at}
        title={`Page ${n} of ${count}`}
        onClose={() => dialog.current?.close()}
        turn={count > 1 ? { back: n > 1 ? () => turn(n - 1) : undefined, on: n < count ? () => turn(n + 1) : undefined } : undefined}
      />
    </dialog>
  )
}

function Tool({ label, icon: Icon, onClick, disabled }: { label: string; icon: LucideIcon; onClick?: () => void; disabled?: boolean }) {
  return (
    <button type="button" aria-label={label} onClick={onClick} disabled={disabled} className={iconButtonClass}>
      <Icon aria-hidden="true" className="size-5" />
    </button>
  )
}

interface ZoomedProps {
  page: { width: number; height: number }
  src: string
  /** The picture already on the page, shown until the sharp one is in. */
  small: string
  at: [number, number]
  title: string
  turn?: { back?: () => void; on?: () => void }
  onClose: () => void
}

const DOUBLE_TAP_MS = 320

function Zoomed({ page, src, small, at, title, turn, onClose }: ZoomedProps) {
  const view = useRef<HTMLDivElement>(null)
  const [box, setBox] = useState({ width: window.innerWidth, height: window.innerHeight })
  const [chosen, setChosen] = useState<number>() // until zoomed by hand, the scale it opened with
  const scale = chosen ?? startScale(page, box)
  const fit = fitted(page, box)
  const [width, height] = [fit.width * scale, fit.height * scale]
  // What to keep in place through the next change of size: a part of the page, and where it is.
  const hold = useRef({ part: at, x: box.width / 2, y: box.height / 2 })
  const now = useRef({ scale, width, height, box })

  useLayoutEffect(() => {
    const measure = () => {
      const el = view.current
      if (el?.clientWidth) setBox({ width: el.clientWidth, height: el.clientHeight })
    }
    measure()
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [])

  useLayoutEffect(() => {
    now.current = { scale, width, height, box }
    const el = view.current
    if (!el) return
    const { part, x, y } = hold.current
    el.scrollLeft = scrollFor(part[0], x, box.width, width)
    el.scrollTop = scrollFor(part[1], y, box.height, height)
  }, [scale, width, height, box])

  /** Zooms to a scale, keeping what is at this place on the screen where it is. */
  const zoom = useCallback((to: number, x?: number, y?: number) => {
    const el = view.current
    if (!el) return
    const { width: w, height: h, box: b } = now.current
    const [px, py] = [x ?? b.width / 2, y ?? b.height / 2]
    hold.current = { part: [partAt(el.scrollLeft, px, b.width, w), partAt(el.scrollTop, py, b.height, h)], x: px, y: py }
    setChosen(clampScale(to))
  }, [])

  // Two fingers zoom; one scrolls by itself. React's own touch handlers cannot stop the browser.
  useEffect(() => {
    const el = view.current
    if (!el) return
    let from: { apart: number; scale: number } | undefined
    const apart = (t: TouchList) => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY)
    const start = (e: TouchEvent) => {
      from = e.touches.length === 2 ? { apart: apart(e.touches), scale: now.current.scale } : undefined
    }
    const move = (e: TouchEvent) => {
      if (!from || e.touches.length !== 2) return
      e.preventDefault()
      const edge = el.getBoundingClientRect()
      const [a, b] = [e.touches[0], e.touches[1]]
      zoom((from.scale * apart(e.touches)) / from.apart, (a.clientX + b.clientX) / 2 - edge.left, (a.clientY + b.clientY) / 2 - edge.top)
    }
    el.addEventListener('touchstart', start, { passive: true })
    el.addEventListener('touchmove', move, { passive: false })
    el.addEventListener('touchend', start, { passive: true })
    return () => {
      el.removeEventListener('touchstart', start)
      el.removeEventListener('touchmove', move)
      el.removeEventListener('touchend', start)
    }
  }, [zoom])

  // A mouse drags the page along, as a finger does.
  const drag = useRef<{ x: number; y: number; left: number; top: number; moved: boolean }>(undefined)
  function grab(e: PointerEvent<HTMLDivElement>) {
    if (e.pointerType !== 'mouse' || e.button !== 0) return
    drag.current = { x: e.clientX, y: e.clientY, left: e.currentTarget.scrollLeft, top: e.currentTarget.scrollTop, moved: false }
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  function pull(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current
    if (!d || !e.buttons) return
    if (Math.hypot(e.clientX - d.x, e.clientY - d.y) > 4) d.moved = true
    e.currentTarget.scrollLeft = d.left - (e.clientX - d.x)
    e.currentTarget.scrollTop = d.top - (e.clientY - d.y)
  }

  // Two taps close together: not `dblclick`, which an iPhone does not always send.
  const tap = useRef({ time: -Infinity, x: 0, y: 0 })
  function tapped(e: MouseEvent<HTMLDivElement>) {
    const moved = drag.current?.moved
    drag.current = undefined
    if (moved) return
    const last = tap.current
    tap.current = { time: e.timeStamp, x: e.clientX, y: e.clientY }
    if (e.timeStamp - last.time > DOUBLE_TAP_MS || Math.hypot(e.clientX - last.x, e.clientY - last.y) > 30) return
    tap.current.time = -Infinity
    const edge = e.currentTarget.getBoundingClientRect()
    zoom(scale > 1.05 ? 1 : Math.max(2.5, startScale(page, box)), e.clientX - edge.left, e.clientY - edge.top)
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex shrink-0 items-center gap-1 border-b border-line-soft pt-[max(0.5rem,env(safe-area-inset-top))] pr-[max(0.5rem,env(safe-area-inset-right))] pb-2 pl-[max(1rem,env(safe-area-inset-left))]">
        <p className="mr-auto text-small whitespace-nowrap text-muted">{title}</p>
        {turn && (
          <>
            <Tool label="Previous page" icon={ChevronLeft} onClick={turn.back} disabled={!turn.back} />
            <Tool label="Next page" icon={ChevronRight} onClick={turn.on} disabled={!turn.on} />
          </>
        )}
        <Tool label="Zoom out" icon={Minus} onClick={() => zoom(scale / 1.5)} disabled={scale <= 1} />
        <Tool label="Zoom in" icon={Plus} onClick={() => zoom(scale * 1.5)} />
        <Tool label="Close" icon={X} onClick={onClose} />
      </div>
      <div
        ref={view}
        // Reached by the keyboard, so the arrow keys scroll it.
        tabIndex={0}
        role="region"
        aria-label="The page, zoomed in"
        onPointerDown={grab}
        onPointerMove={pull}
        onClick={tapped}
        className="flex min-h-0 flex-1 cursor-grab touch-pan-x touch-pan-y overflow-auto overscroll-contain select-none [scrollbar-width:none] active:cursor-grabbing"
      >
        <img
          src={src}
          alt={title}
          draggable={false}
          style={{ width, height, backgroundImage: `url("${small}")` }}
          className="m-auto max-w-none shrink-0 bg-white bg-size-[100%_100%]"
        />
      </div>
    </div>
  )
}
