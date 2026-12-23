import { Plus } from 'lucide-react'
import { Button } from './Button'

/** On a phone, where a page's form sits under its list: "Add", which goes to the form's first field. */
export function JumpToForm({ field, label }: { field: string; label: string }) {
  return (
    <Button size="sm" aria-label={label} className="lg:hidden" onClick={() => document.getElementById(field)?.focus()}>
      <Plus aria-hidden="true" className="size-4" />
      Add
    </Button>
  )
}
