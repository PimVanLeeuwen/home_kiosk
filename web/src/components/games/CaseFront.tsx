import { cn } from '../../lib/cn'
import { GAME_COLOURS, playersLabel, playersText, type Game } from '../../lib/games'
import { duration } from '../../lib/recipes'

interface Props {
  game: Pick<Game, 'name' | 'min_players' | 'max_players' | 'minutes' | 'colour'> & { hasManual: boolean }
  className?: string
}

/**
 * A game as the front of its printed case (mockup, approved): a coloured line with the thumb
 * notch in the lid, the name and the players in the same colour, the playing time under it.
 */
export function CaseFront({ game, className }: Props) {
  const colour = GAME_COLOURS[game.colour]
  const facts = [game.minutes && duration(game.minutes), !game.hasManual && 'no manual yet'].filter(Boolean).join(' · ')
  return (
    <span
      style={{ color: colour }}
      className={cn(
        'relative flex min-h-[74px] items-center gap-3.5 overflow-hidden rounded-tile border border-line-soft bg-card px-4.5 pt-4 pb-3 lg:min-h-[92px]',
        className,
      )}
    >
      <span aria-hidden="true" className="absolute inset-x-0 top-0 h-[3px] bg-current" />
      <span
        aria-hidden="true"
        className="absolute -top-2.5 left-1/2 h-4.5 w-16 -translate-x-1/2 rounded-[50%] border border-line-soft bg-canvas"
      />
      <span className="min-w-0 flex-1">
        <span className="eyebrow block text-title leading-snug break-words">{game.name}</span>
        {facts && <span className="block text-small text-muted">{facts}</span>}
      </span>
      <span className="flex shrink-0 items-center gap-1.5 text-heading font-semibold">
        {/* The person as printed on the case. */}
        <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5 fill-current">
          <circle cx="12" cy="7" r="5" />
          <path d="M2 22c0-6 4-9 10-9s10 3 10 9z" />
        </svg>
        <span aria-hidden="true">{playersText(game)}</span>
        <span className="sr-only">{playersLabel(game)}</span>
      </span>
    </span>
  )
}
