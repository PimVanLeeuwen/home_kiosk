import { ChevronDown, Pencil, RotateCcw, Send } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, sendJson } from '../../lib/api'
import { cn } from '../../lib/cn'
import type { AlertMessage, AlertSettings, MessageTemplate } from '../../lib/types'
import { useApi } from '../../lib/useApi'
import { buttonClass, iconButtonClass, inputClass, primaryButtonClass } from './fields'
import { PhonePreview } from './PhonePreview'
import { TelegramText } from './TelegramText'
import { Loading, Unavailable } from '../ui/states'
import { Surface } from '../ui/Card'
import { Tag } from '../ui/Tag'
import { PATHS } from '../../lib/paths'

const ENDPOINT = '/api/alerts/templates'
const PREVIEW_DELAY_MS = 300

/** A Telegram-like bubble for a message. */
function Bubble({ html, label }: { html: string; label: string }) {
  return (
    <div
      role="figure"
      aria-label={label}
      className="rounded-tile rounded-bl-tag border border-line-soft bg-raised px-3.5 py-2.5 text-small leading-relaxed break-words whitespace-pre-wrap"
    >
      <TelegramText html={html} />
    </div>
  )
}

interface EditorProps {
  template: MessageTemplate
  parentLabel: string | undefined
  /** The category name the message goes out under, its parent's for a line template. */
  category: string | null
  /** Messages go through ntfy: also show the phone's banner. */
  ntfy: boolean
  onSaved: (next: MessageTemplate) => void
  onClose: () => void
}

function Editor({ template, parentLabel, category, ntfy, onSaved, onClose }: EditorProps) {
  const [text, setText] = useState(template.text)
  const [preview, setPreview] = useState({ html: template.preview, error: null as string | null })
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState<{ ok: boolean; text: string }>()
  const area = useRef<HTMLTextAreaElement>(null)
  const path = `${ENDPOINT}/${template.id}`

  // Live preview with sample values, rendered by the hub so it matches what is sent.
  useEffect(() => {
    let current = true
    const timer = window.setTimeout(() => {
      sendJson<{ html: string; error: string | null }>('POST', `${path}/preview`, { text }).then(
        (next) => current && setPreview(next),
        (err: unknown) =>
          current && setPreview((p) => ({ ...p, error: err instanceof ApiError ? err.message : 'No preview.' })),
      )
    }, PREVIEW_DELAY_MS)
    return () => {
      current = false
      window.clearTimeout(timer)
    }
  }, [path, text])

  function insert(name: string) {
    const el = area.current
    const token = `{${name}}`
    const start = el?.selectionStart ?? text.length
    const end = el?.selectionEnd ?? text.length
    setText(text.slice(0, start) + token + text.slice(end))
    requestAnimationFrame(() => {
      el?.focus()
      el?.setSelectionRange(start + token.length, start + token.length)
    })
  }

  async function act(run: () => Promise<void>) {
    setBusy(true)
    setNote(undefined)
    try {
      await run()
    } catch (err) {
      setNote({ ok: false, text: err instanceof ApiError ? err.message : 'That did not work.' })
    } finally {
      setBusy(false)
    }
  }

  const save = () =>
    act(async () => {
      onSaved(await sendJson<MessageTemplate>('PUT', path, { text }))
      onClose()
    })

  const reset = () =>
    act(async () => {
      const next = await sendJson<MessageTemplate>('DELETE', path)
      onSaved(next)
      setText(next.text)
      setNote({ ok: true, text: 'Back to the built-in text.' })
    })

  const test = () =>
    act(async () => {
      const sent = await sendJson<AlertMessage>('POST', `${path}/test`, { text })
      setNote(
        sent.status === 'failed'
          ? { ok: false, text: `Not sent: ${sent.error ?? 'it was refused'}.` }
          : { ok: true, text: `Test sent ${sent.channel === 'ntfy' ? 'to your phone' : 'to Telegram'} with the sample values.` },
      )
    })

  return (
    <form
      aria-label={`Edit ${template.label}`}
      onSubmit={(e) => {
        e.preventDefault()
        save()
      }}
      className="mt-3 grid gap-4 lg:grid-cols-2"
    >
      <div className="min-w-0 space-y-3">
        <label className="block">
          <span className="mb-1.5 block text-small text-muted">Message text</span>
          <textarea
            ref={area}
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={Math.min(14, Math.max(3, text.split('\n').length + 1))}
            spellCheck={false}
            className={cn(inputClass, 'font-mono text-small leading-relaxed')}
          />
        </label>
        <div>
          <p className="mb-1.5 text-small text-muted">
            Placeholders <span className="text-faint">(click to insert)</span>
          </p>
          <ul className="flex flex-wrap gap-1.5">
            {template.placeholders.map((p) => (
              <li key={p.name}>
                <button
                  type="button"
                  onClick={() => insert(p.name)}
                  title={p.description}
                  className="rounded-tag border border-line bg-raised px-2 py-1 font-mono text-small text-accent-fg hover:border-accent-line"
                >
                  {`{${p.name}}`}
                  <span className="sr-only">: {p.description}</span>
                </button>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-small text-faint">
            Allowed tags: {'<b> <i> <u> <s> <code> <pre> <blockquote>'}, {'<blockquote expandable>'} for a quote folded until tapped, and {'<a href="{url}">'} with the address from a placeholder; Telegram allows no other tags inside {'<pre>'}, and no {'<code>'} or {'<pre>'} inside a quote. A line that only has an empty placeholder is left out.
          </p>
        </div>
      </div>

      <div className="min-w-0 space-y-3">
        <p className="text-small text-muted">
          Preview with sample values{parentLabel ? `, inside the ${parentLabel}` : ''}
        </p>
        <Bubble html={preview.html} label="Preview" />
        {ntfy && (
          <>
            <p className="text-small text-muted">On your phone (ntfy, plain text)</p>
            <PhonePreview html={preview.html} category={category} />
          </>
        )}
        {preview.error && (
          <p role="alert" className="text-small text-down">
            {preview.error}
          </p>
        )}
        {note && (
          <p role="status" className={cn('text-small', note.ok ? 'text-up' : 'text-down')}>
            {note.text}
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <button type="submit" disabled={busy || !!preview.error} className={primaryButtonClass}>
            Save
          </button>
          <button type="button" onClick={test} disabled={busy || !!preview.error} className={buttonClass}>
            <Send aria-hidden="true" className="size-4" />
            Send test
          </button>
          {(template.customised || text !== template.default) && (
            <button type="button" onClick={reset} disabled={busy} className={buttonClass}>
              <RotateCcw aria-hidden="true" className="size-4" />
              Reset to default
            </button>
          )}
          <button type="button" onClick={onClose} className={buttonClass}>
            Cancel
          </button>
        </div>
      </div>
    </form>
  )
}

/** The wording of every message the hub sends, grouped as in the hub. */
export function MessageTemplates() {
  const api = useApi<MessageTemplate[]>(ENDPOINT)
  const delivery = useApi<AlertSettings>('/api/alerts/settings')
  const ntfy = !!(delivery.data?.ntfy?.configured && delivery.data.ntfy.enabled)
  const [local, setLocal] = useState<MessageTemplate[]>()
  const [editing, setEditing] = useState<string | null>(null)
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set())
  const items = local ?? api.data

  if (!items)
    return api.error ? (
      <Unavailable what="The messages" plural />
    ) : (
      <Loading />
    )

  const groups = [...new Set(items.map((t) => t.group))]
  const labelOf = (id: string | null) => items.find((t) => t.id === id)?.label.toLowerCase()
  const replace = (next: MessageTemplate) => setLocal(items.map((t) => (t.id === next.id ? next : t)))

  return (
    <div className="space-y-4">
      <p className="text-muted">
        How the messages are worded{ntfy ? ': in Telegram, and as plain text through ntfy' : ' in Telegram'}. Who gets what, quiet hours and the rules themselves are on the{' '}
        <Link to={`${PATHS.alerts}?view=settings`} className="text-accent-fg hover:underline">
          Alerts page
        </Link>
        .
      </p>
      {groups.map((group, gi) => {
        const inGroup = items.filter((t) => t.group === group)
        const customised = inGroup.filter((t) => t.customised).length
        const isOpen = open.has(group)
        const listId = `message-group-${gi}`
        const toggle = () =>
          setOpen((now) => (now.has(group) ? new Set([...now].filter((g) => g !== group)) : new Set([...now, group])))
        return (
          <Surface as="section" padding="compact" key={group} aria-label={group}>
            {/* Folded by default: the groups together hold dozens of messages. */}
            <h3 className="text-small font-semibold text-muted">
              <button
                type="button"
                aria-expanded={isOpen}
                aria-controls={listId}
                onClick={toggle}
                className="flex w-full items-center gap-3 rounded-control px-1 py-0.5 text-left hover:text-fg"
              >
                <span className="flex-1">{group}</span>
                <span className="font-normal text-faint">
                  {inGroup.length} {inGroup.length === 1 ? 'message' : 'messages'}
                  {customised > 0 && `, ${customised} customised`}
                </span>
                <ChevronDown aria-hidden="true" className={cn('size-4 shrink-0 text-faint transition-transform', isOpen && 'rotate-180')} />
              </button>
            </h3>
            {isOpen && (
              <ul id={listId} className="mt-1 divide-y divide-line-soft">
                {inGroup.map((t) => (
                  <li key={t.id} className={cn('px-1 py-2.5', t.parent && 'pl-5')}>
                    <div className="flex items-start gap-3">
                      <div className="min-w-0 flex-1">
                        <p className="font-medium">
                          {t.label}
                          {t.customised && (
                            <Tag variant="outline" tone="accent" className="ml-2 align-middle">
                              Customised
                            </Tag>
                          )}
                        </p>
                        <p className="text-small text-muted">
                          {t.description}
                          {t.category && <span className="text-faint"> · routed as {t.category}</span>}
                        </p>
                      </div>
                      {editing !== t.id && (
                        <button type="button" aria-label={`Edit ${t.label}`} onClick={() => setEditing(t.id)} className={iconButtonClass}>
                          <Pencil aria-hidden="true" className="size-4" />
                        </button>
                      )}
                    </div>
                    {editing === t.id && (
                      <Editor
                        template={t}
                        parentLabel={t.parent ? labelOf(t.parent) : undefined}
                        category={t.category ?? items.find((p) => p.id === t.parent)?.category ?? null}
                        ntfy={ntfy}
                        onSaved={replace}
                        onClose={() => setEditing(null)}
                      />
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Surface>
        )
      })}
    </div>
  )
}
