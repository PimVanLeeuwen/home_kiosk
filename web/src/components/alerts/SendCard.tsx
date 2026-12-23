import { Send } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { ApiError, sendJson } from '../../lib/api'
import { cn } from '../../lib/cn'
import type { AlertMessage, AlertSettings } from '../../lib/types'
import { Card } from '../ui/Card'
import { buttonClass } from '../ui/buttonStyles'
import { inputClass } from '../ui/fieldStyles'

/** A message of your own to a chat, on the Alerts page's Settings side; it then shows up under Messages. */
export function SendCard({ settings }: { settings: AlertSettings }) {
  const [text, setText] = useState('')
  const [chat, setChat] = useState(settings.chats[0]?.key ?? 'nas')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string>()
  const [sent, setSent] = useState(false)

  async function send(event: FormEvent) {
    event.preventDefault()
    setSending(true)
    setError(undefined)
    setSent(false)
    try {
      const message = await sendJson<AlertMessage>('POST', '/api/alerts/send', { chat, text })
      if (message.status === 'failed') setError(`Not sent: ${message.error}`)
      else {
        setText('')
        setSent(true)
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Sending failed.')
    } finally {
      setSending(false)
    }
  }

  return (
    <Card title="Send a message">
      <form onSubmit={send} aria-label="Send a message" className="flex flex-wrap items-start gap-2">
        <label className="min-w-0 flex-1 basis-64">
          <span className="sr-only">Message</span>
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            required
            maxLength={3000}
            rows={1}
            placeholder="Send a message… (first line is the title)"
            className={cn(inputClass, 'block min-h-[40px] resize-y')}
          />
        </label>
        <label className="flex items-center gap-2 text-small text-muted">
          <span className="sr-only">To</span>
          <select value={chat} onChange={(e) => setChat(e.target.value)} className={cn(inputClass, 'w-auto')}>
            {settings.chats.map((c) => (
              <option key={c.key} value={c.key}>
                to {c.label}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" disabled={sending || !text.trim()} className={buttonClass('primary')}>
          <Send aria-hidden="true" className="size-4" />
          {sending ? 'Sending…' : 'Send'}
        </button>
        <p role="status" className="w-full text-small text-up empty:hidden">
          {sent && 'Sent'}
        </p>
        {error && (
          <p role="alert" className="w-full text-small text-down">
            {error}
          </p>
        )}
      </form>
    </Card>
  )
}
