import { Share } from 'lucide-react'
import { useRef, useState } from 'react'
import { pdfUrl, type Game, type GameManual } from '../../lib/games'
import { Button } from '../ui/Button'

const PDF = 'application/pdf'

/** Whether this browser can share files: a phone over HTTPS can, most others cannot. */
const canShare = () =>
  typeof navigator.canShare === 'function' && navigator.canShare({ files: [new File([''], 'a.pdf', { type: PDF })] })

interface Props {
  game: Pick<Game, 'id' | 'name'>
  manual: GameManual
  onProblem: (problem?: string) => void
}

/**
 * Hands the manual to the phone's share sheet: to Files for a game taken along, or to someone
 * else. Nothing where the browser cannot share files; Open PDF is beside it.
 */
export function SharePdf({ game, manual, onProblem }: Props) {
  const [state, setState] = useState<'idle' | 'loading' | 'ready'>('idle')
  const file = useRef<File>(undefined)
  if (!canShare()) return null

  async function share() {
    onProblem(undefined)
    try {
      if (!file.current) {
        setState('loading')
        const response = await fetch(pdfUrl(game, manual))
        if (!response.ok) throw new Error(`The hub answered ${response.status}.`)
        file.current = new File([await response.blob()], `${game.name.replace(/[/\\:]/g, ' ')}.pdf`, { type: PDF })
      }
      await navigator.share({ files: [file.current] })
      setState('idle')
    } catch (err) {
      const name = err instanceof Error ? err.name : ''
      // Loading took too long after the tap for the browser to open the sheet: one more tap does.
      if (name === 'NotAllowedError' && file.current) return setState('ready')
      setState('idle')
      if (name !== 'AbortError') onProblem('The PDF could not be shared. Open it instead.')
    }
  }

  return (
    <Button variant="primary" onClick={share} disabled={state === 'loading'} className="min-h-11 flex-1">
      <Share aria-hidden="true" className="size-4" />
      {state === 'loading' ? 'Loading…' : state === 'ready' ? 'Tap to share' : 'Share PDF'}
    </Button>
  )
}
