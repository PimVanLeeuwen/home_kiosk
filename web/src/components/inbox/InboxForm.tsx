import { FileText, Image as ImageIcon, Paperclip, X } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { formatBytes } from '../../lib/format'
import { ACCEPT, filesProblem, MAX_FILES, MAX_NOTE } from '../../lib/inbox'
import { cn } from '../../lib/cn'
import { Button } from '../ui/Button'
import { buttonClass, iconButtonClass } from '../ui/buttonStyles'
import { inputClass } from '../ui/fieldStyles'

const label = 'mb-1.5 block text-small font-medium text-muted'

interface Props {
  busy: boolean
  /** Sends the item; true when the hub kept it, which clears the form. */
  onSubmit: (note: string, files: File[]) => Promise<boolean>
}

/** Drop something in the inbox: photos or PDFs (a phone offers its camera here), and a line. */
export function InboxForm({ busy, onSubmit }: Props) {
  const [files, setFiles] = useState<File[]>([])
  const [note, setNote] = useState('')
  const [problem, setProblem] = useState<string>()
  const picker = useRef<HTMLInputElement>(null)

  function add(picked: FileList | null) {
    if (!picked?.length) return
    const next = [...files, ...Array.from(picked)]
    setFiles(next)
    setProblem(filesProblem(next))
    if (picker.current) picker.current.value = '' // the same file can be picked again after removing it
  }

  function remove(index: number) {
    const next = files.filter((_, i) => i !== index)
    setFiles(next)
    setProblem(filesProblem(next))
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!files.length && !note.trim()) return setProblem('Add a file or a note.')
    const wrong = filesProblem(files)
    if (wrong) return setProblem(wrong)
    setProblem(undefined)
    if (await onSubmit(note, files)) {
      setFiles([])
      setNote('')
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-4" aria-label="Add to the inbox">
      <div>
        <p id="inbox-files-label" className={label}>
          Files <span className="font-normal text-faint">(photos or PDFs, up to {MAX_FILES})</span>
        </p>
        {/* The browser's own control would say "No file chosen" after each pick (it is cleared
            so a removed file can be picked again); the list below says what is chosen. */}
        <input
          ref={picker}
          id="inbox-files"
          type="file"
          multiple
          accept={ACCEPT}
          disabled={busy}
          aria-labelledby="inbox-files-label"
          onChange={(e) => add(e.target.files)}
          className="peer sr-only"
        />
        <label
          htmlFor="inbox-files"
          className={cn(buttonClass('secondary', 'sm'), 'cursor-pointer peer-focus-visible:border-accent-line peer-disabled:opacity-40')}
        >
          <Paperclip aria-hidden="true" className="size-4" />
          {files.length ? 'Add more' : 'Choose files'}
        </label>
        {files.length > 0 && (
          <ul aria-label="Chosen files" className="mt-2 grid gap-1">
            {files.map((f, i) => {
              const Icon = f.type === 'application/pdf' ? FileText : ImageIcon
              return (
                <li key={`${f.name}-${i}`} className="flex items-center gap-2 rounded-control bg-raised/60 py-0.5 pr-0.5 pl-2">
                  <Icon aria-hidden="true" className="size-4 shrink-0 text-faint" />
                  <span className="min-w-0 flex-1 truncate text-small">{f.name}</span>
                  <span className="shrink-0 text-small text-faint">{formatBytes(f.size)}</span>
                  <button type="button" aria-label={`Leave out ${f.name}`} className={iconButtonClass} onClick={() => remove(i)} disabled={busy}>
                    <X aria-hidden="true" className="size-4" />
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </div>
      <div>
        <label htmlFor="inbox-note" className={label}>
          Note <span className="font-normal text-faint">(what it is, anything Claude should know)</span>
        </label>
        <textarea
          id="inbox-note"
          className={inputClass}
          rows={3}
          maxLength={MAX_NOTE}
          value={note}
          placeholder="BHV certificate, valid two years"
          onChange={(e) => setNote(e.target.value)}
        />
      </div>
      {problem && (
        <p role="alert" className="text-small text-down">
          {problem}
        </p>
      )}
      <div>
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? 'Sending…' : 'Add to inbox'}
        </Button>
      </div>
    </form>
  )
}
