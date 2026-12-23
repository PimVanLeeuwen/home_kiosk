import { Check } from 'lucide-react'
import { cn } from '../../lib/cn'

interface Props {
  /** What it ticks off: "Bins out". */
  name: string
  done?: boolean
  disabled?: boolean
  onClick: () => void
  className?: string
}

/** The round tick before a reminder or a todo. */
export function TickButton({ name, done = false, disabled, onClick, className }: Props) {
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={done}
      aria-label={`${name} done`}
      disabled={disabled}
      onClick={onClick}
      className={cn(
        'hit grid size-6 shrink-0 place-items-center rounded-full border disabled:opacity-50',
        done ? 'border-up/60 bg-up/20 text-up' : 'border-line-strong text-transparent hover:border-accent-line hover:text-faint',
        className,
      )}
    >
      <Check aria-hidden="true" className="size-3.5" />
    </button>
  )
}
