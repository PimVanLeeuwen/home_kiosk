import { FileText, Trash2 } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { cn } from '../../lib/cn'
import { formatBytes } from '../../lib/format'
import { COLOUR_NAMES, draftOf, draftProblem, manualProblem, MAX_MANUAL_MB, preview, submission, type GameDraft } from '../../lib/gameForm'
import { GAME_COLOURS, type Game } from '../../lib/games'
import { Button } from '../ui/Button'
import { buttonClass } from '../ui/buttonStyles'
import { inputClass } from '../ui/fieldStyles'
import { CaseFront } from './CaseFront'

const label = 'mb-1.5 block text-small font-medium text-muted'

interface Props {
  /** The game being changed; absent when adding one. */
  game?: Game
  /** Saves; throws with why not, which shows under the form. */
  onSave: (body: Awaited<ReturnType<typeof submission>>) => Promise<void>
  onDelete?: () => Promise<void>
  onCancel: () => void
}

/** Add or change a game, its case front on top following along (mockup, approved). */
export function GameForm({ game, onSave, onDelete, onCancel }: Props) {
  const [draft, setDraft] = useState(() => draftOf(game))
  const [manual, setManual] = useState<File>()
  const [problem, setProblem] = useState<string>()
  const [busy, setBusy] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const picker = useRef<HTMLInputElement>(null)
  const set = (change: Partial<GameDraft>) => setDraft((was) => ({ ...was, ...change }))

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setProblem(undefined)
    try {
      await work()
    } catch (err) {
      setProblem(err instanceof Error ? err.message : 'The hub did not answer.')
      setBusy(false)
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    const wrong = draftProblem(draft, manual)
    if (wrong) return setProblem(wrong)
    run(async () => onSave(await submission(draft, manual)))
  }

  function pick(file?: File) {
    if (picker.current) picker.current.value = '' // the same file can be picked again
    if (!file) return
    const wrong = manualProblem(file)
    setProblem(wrong)
    if (!wrong) setManual(file)
  }

  const number = (key: 'min' | 'max' | 'minutes', text: string, max: number, placeholder?: string) => (
    <div className="min-w-0">
      <label htmlFor={`game-${key}`} className={label}>
        {text}
      </label>
      <input
        id={`game-${key}`}
        className={inputClass}
        inputMode="numeric"
        autoComplete="off"
        maxLength={String(max).length}
        placeholder={placeholder}
        value={draft[key]}
        onChange={(e) => set({ [key]: e.target.value })}
      />
    </div>
  )

  return (
    <form onSubmit={submit} noValidate aria-label={game ? `Edit ${game.name}` : 'Add a game'} className="grid max-w-md gap-4.5">
      <div aria-hidden="true">
        <CaseFront game={preview(draft, !!(manual || game?.manual))} />
      </div>
      <div>
        <label htmlFor="game-name" className={label}>
          Name
        </label>
        <input id="game-name" className={inputClass} maxLength={60} autoComplete="off" value={draft.name} onChange={(e) => set({ name: e.target.value })} />
      </div>
      <div className="grid grid-cols-3 gap-2.5">
        {number('min', 'Players from', 99)}
        {number('max', 'Players to', 99)}
        {number('minutes', 'Minutes', 999, 'Unknown')}
      </div>
      <fieldset>
        <legend className={label}>Colour</legend>
        <div className="flex justify-between gap-1.5">
          {COLOUR_NAMES.map((name) => (
            <label key={name} className="relative grid h-11 min-w-0 flex-1 cursor-pointer place-items-center">
              <input
                type="radio"
                name="game-colour"
                value={name}
                aria-label={name}
                checked={draft.colour === name}
                onChange={() => set({ colour: name })}
                className="peer sr-only"
              />
              <span
                style={{ backgroundColor: GAME_COLOURS[name] }}
                className="size-9 max-w-full rounded-control outline-offset-2 outline-fg peer-checked:outline-2 peer-focus-visible:outline-2 peer-focus-visible:outline-accent-line"
              />
            </label>
          ))}
        </div>
      </fieldset>
      <div className="relative">
        <p id="game-manual-label" className={label}>
          Manual <span className="font-normal text-faint">(a PDF, up to {MAX_MANUAL_MB} MB)</span>
        </p>
        <input
          ref={picker}
          id="game-manual"
          type="file"
          accept="application/pdf,.pdf"
          aria-labelledby="game-manual-label"
          disabled={busy}
          onChange={(e) => pick(e.target.files?.[0])}
          className="peer sr-only"
        />
        <label
          htmlFor="game-manual"
          className={cn(buttonClass('secondary'), 'min-h-11 w-full cursor-pointer justify-start peer-focus-visible:border-accent-line peer-disabled:opacity-40')}
        >
          <FileText aria-hidden="true" className="size-4 shrink-0" />
          {manual ? (
            <>
              <span className="min-w-0 flex-1 truncate">{manual.name}</span>
              <span className="text-faint">{formatBytes(manual.size)}</span>
            </>
          ) : game?.manual ? (
            'Replace the PDF'
          ) : (
            'Choose a PDF'
          )}
        </label>
      </div>
      {problem && (
        <p role="alert" className="text-small text-down">
          {problem}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" variant="primary" disabled={busy} className="min-h-11 flex-1">
          {busy ? 'Saving…' : 'Save'}
        </Button>
        <Button onClick={onCancel} disabled={busy} className="min-h-11 flex-1">
          Cancel
        </Button>
      </div>
      {onDelete &&
        (confirming ? (
          <div role="group" aria-label="Delete for good?" className="flex flex-wrap items-center gap-2 border-t border-line-soft pt-4">
            <p className="basis-full text-small text-muted">Delete this game and its manual for good? There is no undo.</p>
            <Button variant="danger" disabled={busy} onClick={() => run(onDelete)}>
              Delete for good
            </Button>
            <Button disabled={busy} onClick={() => setConfirming(false)}>
              Keep it
            </Button>
          </div>
        ) : (
          <div className="border-t border-line-soft pt-4">
            <Button variant="danger" disabled={busy} onClick={() => setConfirming(true)}>
              <Trash2 aria-hidden="true" className="size-4" />
              Delete game
            </Button>
          </div>
        ))}
    </form>
  )
}
