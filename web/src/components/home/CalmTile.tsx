import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Surface } from '../ui/Card'
import { Loading, StaleNote, Unavailable } from '../ui/states'
import { headerId, titleClass } from '../ui/titleStyles'

interface Props {
  title: string
  /** The page behind the tile; the whole tile leads there. */
  to?: string
  /** The one figure, large. */
  figure?: ReactNode
  /** A word or unit beside the figure, small ("today", "632 ppm"). */
  unit?: ReactNode
  /** One line under the figure. */
  note?: ReactNode
  /** A small version of the page's picture. */
  children?: ReactNode
  stale?: boolean
  /** What is missing when its source does not answer ("The weather"). */
  what: string
  loading?: boolean
  error?: unknown
}

/**
 * One of Today's calm cards as a small tile (plan.md M38): one figure, one line and a small
 * picture, the whole tile leading to its page. Half the width of a phone.
 */
export function CalmTile({ title, to, figure, unit, note, children, stale, what, loading, error }: Props) {
  const id = headerId(title)
  return (
    <Surface
      as="section"
      aria-labelledby={id}
      className="flex flex-col has-[a:focus-visible]:outline-2 has-[a:focus-visible]:-outline-offset-2 has-[a:focus-visible]:outline-accent"
    >
      <h2 id={id} className={titleClass}>
        {to ? (
          <Link to={to} className="group flex justify-between gap-2 outline-none after:absolute after:inset-0 hover:text-fg">
            {title}
            <span aria-hidden="true" className="font-medium text-accent-fg transition-transform group-hover:translate-x-0.5">
              →
            </span>
          </Link>
        ) : (
          title
        )}
      </h2>
      {loading ? (
        <div className="mt-1.5 text-small">{error ? <Unavailable what={what} /> : <Loading />}</div>
      ) : (
        <>
          {figure != null && (
            <p className="mt-1 text-stat leading-tight font-semibold tracking-tight tabular-nums">
              {figure}
              {unit && <small className="ml-1.5 text-small font-medium tracking-normal text-muted">{unit}</small>}
            </p>
          )}
          {note && <p className="mt-0.5 text-small text-muted">{note}</p>}
          {children && <div className={figure != null ? 'mt-auto pt-3' : 'mt-3'}>{children}</div>}
          {stale && <StaleNote />}
        </>
      )}
    </Surface>
  )
}
