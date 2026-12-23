import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { DeliveryCard } from '../components/alerts/DeliveryCard'
import { IncidentsCard } from '../components/alerts/IncidentsCard'
import { MessageLog } from '../components/alerts/MessageLog'
import { SendCard } from '../components/alerts/SendCard'
import { RulesCard } from '../components/alerts/RulesCard'
import { Card } from '../components/ui/Card'
import { Loading, Unavailable } from '../components/ui/states'
import { Segmented } from '../components/ui/Segmented'
import { PageHeader } from '../components/PageHeader'
import { Pill } from '../components/ui/Pill'
import { openTone } from '../lib/incidents'
import { useOpenIncidents } from '../lib/openIncidents'
import type { AlertSettings, Incident } from '../lib/types'
import { useApi } from '../lib/useApi'
import { Tag } from '../components/ui/Tag'

const COMMANDS = [
  ['/status', 'NAS, containers, open alerts'],
  ['/backup', 'Last run per volume'],
  ['/portfolio', 'Value and top movers'],
]

type View = 'messages' | 'settings'
const VIEWS: [View, string][] = [
  ['messages', 'Messages'],
  ['settings', 'Settings'],
]

/** What is open and what the hub sent; the rules, delivery and a message of your own under Settings (`?view=settings`). */
export function AlertsPage() {
  const loaded = useApi<AlertSettings>('/api/alerts/settings')
  const incidents = useApi<Incident[]>('/api/alerts/incidents', 60_000)
  const now = new Date()
  const openOnes = (incidents.data ?? []).filter((i) => !i.resolved_at && !i.dismissed_at)
  const { reload: reloadLayout } = useOpenIncidents()
  const open = openOnes.length
  const [saved, setSaved] = useState<AlertSettings>()
  const [params, setParams] = useSearchParams()
  const view: View = params.get('view') === 'settings' ? 'settings' : 'messages'
  const settings = saved ?? loaded.data

  const missing = settings && [
    !settings.token_set && 'TELEGRAM_BOT_TOKEN',
    !settings.notify_key_set && 'NOTIFY_KEY',
    ...settings.chats.filter((c) => !c.configured).map((c) => `the chat id for ${c.label}`),
  ].filter(Boolean)

  return (
    <>
      <PageHeader
        title="Alerts"
        subtitle="Everything the hub sends, to your phone or Telegram, and what it listens to"
        status={incidents.data && (open ? <Pill tone={openTone(openOnes)}>{open} open</Pill> : <Pill tone="up">All quiet</Pill>)}
      />

      {!settings && (loaded.error ? <Unavailable what="Alert settings" /> : <Loading />)}

      {settings && (
        <>
          {missing && missing.length > 0 && (
            <p role="alert" className="mb-4 rounded-tile border border-warn/40 bg-warn/10 px-4 py-3 text-small">
              Not set up yet: {missing.join(', ')}. Add {missing.length === 1 ? 'it' : 'them'} to the hub&apos;s .env on
              the NAS.
            </p>
          )}
          <Segmented
            label="Show"
            options={VIEWS}
            value={view}
            onChange={(v) => setParams(v === 'settings' ? { view: v } : {}, { replace: true })}
            stretch
            className="mb-5"
          />
          {view === 'messages' ? (
            // On a phone the open alerts come first.
            <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_22rem]">
              <div className="xl:col-start-2">
                <IncidentsCard
                  incidents={incidents.data}
                  now={now}
                  onChange={() => {
                    incidents.reload()
                    reloadLayout()
                  }}
                />
              </div>
              <div className="min-w-0 xl:col-start-1 xl:row-start-1">
                <MessageLog settings={settings} />
              </div>
            </div>
          ) : (
            <div className="grid items-start gap-5 lg:grid-cols-2">
              <RulesCard />
              <div className="grid gap-5">
                {/* Keyed on the saved settings, so the form resets to what was stored. */}
                <DeliveryCard key={JSON.stringify(settings)} settings={settings} onSaved={setSaved} />
                <SendCard settings={settings} />
                <Card title="Bot commands">
                  <ul className="space-y-1.5 text-small">
                    {COMMANDS.map(([command, what]) => (
                      <li key={command} className="flex items-center justify-between gap-3">
                        <Tag variant="glass" size="caption" mono>{command}</Tag>
                        <span className="text-faint">{what}</span>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-3 text-small text-faint">Answered in the two configured chats only.</p>
                </Card>
              </div>
            </div>
          )}
        </>
      )}
    </>
  )
}
