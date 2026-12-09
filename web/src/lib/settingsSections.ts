import {
  CalendarDays,
  Footprints,
  LayoutGrid,
  ListTodo,
  MessageSquareText,
  Music,
  Newspaper,
  PanelsTopLeft,
  ReceiptText,
  Sparkles,
  TrainFront,
  type LucideIcon,
} from 'lucide-react'

export interface SettingsSection {
  slug: string
  label: string
  icon: LucideIcon
}

/** One page per area, at `/settings/<slug>`; the command palette lists them too. Later milestones add their own. */
export const SETTINGS_SECTIONS: SettingsSection[] = [
  { slug: 'services', label: 'Services', icon: LayoutGrid },
  { slug: 'feeds', label: 'News feeds', icon: Newspaper },
  { slug: 'calendars', label: 'Calendars', icon: CalendarDays },
  { slug: 'train', label: 'Train', icon: TrainFront },
  { slug: 'todos', label: 'Todos', icon: ListTodo },
  { slug: 'invoices', label: 'Invoices', icon: ReceiptText },
  { slug: 'music', label: 'Music', icon: Music },
  { slug: 'running', label: 'Running', icon: Footprints },
  { slug: 'desk-panels', label: 'Desk panels', icon: PanelsTopLeft },
  { slug: 'messages', label: 'Messages', icon: MessageSquareText },
  { slug: 'ai', label: 'AI', icon: Sparkles },
]
