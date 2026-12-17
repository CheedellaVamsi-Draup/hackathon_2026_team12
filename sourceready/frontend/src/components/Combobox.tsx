import { Check, ChevronsUpDown, Search } from 'lucide-react'
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { createPortal } from 'react-dom'

export type ComboOption = {
  value: string
  label: string
  /** A second, quieter line or right-hand note, such as a count. Searched too. */
  hint?: string
}

// Lists this short are easier to scan than to search.
const SEARCH_FROM = 8

/**
 * A select you can type into: a button showing the choice, and a list with a search box.
 * Arrow keys move, Enter picks, Escape closes. The list floats above the page, so a table
 * that scrolls sideways cannot cut it off.
 */
export function Combobox({
  value,
  options,
  onChange,
  placeholder = 'Choose…',
  searchPlaceholder = 'Search…',
  label,
  disabled = false,
  size = 'md',
  className = '',
}: {
  value: string
  options: ComboOption[]
  onChange: (value: string) => void
  placeholder?: string
  searchPlaceholder?: string
  /** For screen readers when no visible label wraps it. */
  label?: string
  disabled?: boolean
  size?: 'sm' | 'md'
  className?: string
}) {
  const id = useId()
  const trigger = useRef<HTMLButtonElement>(null)
  const list = useRef<HTMLUListElement>(null)
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const [place, setPlace] = useState<{ left: number; width: number; top?: number; bottom?: number; maxHeight: number } | null>(null)

  // An empty value shows the placeholder, even when an option with that value exists (such as "No column").
  const chosen = value === '' ? undefined : options.find((o) => o.value === value)
  const searchable = options.length >= SEARCH_FROM
  const shown = useMemo(() => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean)
    if (!words.length) return options
    return options.filter((o) => {
      const text = `${o.label} ${o.hint ?? ''}`.toLowerCase()
      return words.every((w) => text.includes(w))
    })
  }, [options, query])

  // Opens below the button, or above it when there is more room there.
  const measure = () => {
    const box = trigger.current?.getBoundingClientRect()
    if (!box) return
    const below = window.innerHeight - box.bottom - 12
    const above = box.top - 12
    const width = Math.max(box.width, 240)
    const left = Math.min(box.left, window.innerWidth - width - 8)
    setPlace(below >= 260 || below >= above
      ? { left, width, top: box.bottom + 4, maxHeight: Math.min(360, below) }
      : { left, width, bottom: window.innerHeight - box.top + 4, maxHeight: Math.min(360, above) })
  }

  const show = () => {
    if (disabled) return
    setQuery('')
    setActive(Math.max(0, options.findIndex((o) => o.value === value)))
    measure()
    setOpen(true)
  }
  const close = (focusTrigger = true) => {
    setOpen(false)
    if (focusTrigger) trigger.current?.focus()
  }
  const pick = (option: ComboOption | undefined) => {
    if (!option) return
    onChange(option.value)
    close()
  }

  // Closes on a click elsewhere, and when the page scrolls or resizes under it.
  useEffect(() => {
    if (!open) return
    const outside = (e: MouseEvent) => {
      const target = e.target as Node
      if (!trigger.current?.contains(target) && !document.getElementById(`${id}-pop`)?.contains(target)) close(false)
    }
    const away = (e: Event) => {
      if (!document.getElementById(`${id}-pop`)?.contains(e.target as Node)) close(false)
    }
    document.addEventListener('mousedown', outside)
    window.addEventListener('scroll', away, true)
    window.addEventListener('resize', measure)
    return () => {
      document.removeEventListener('mousedown', outside)
      window.removeEventListener('scroll', away, true)
      window.removeEventListener('resize', measure)
    }
  }, [open, id])

  // Keeps the highlighted option in view.
  useLayoutEffect(() => {
    if (open) list.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)?.scrollIntoView({ block: 'nearest' })
  }, [active, open])

  const keys = (e: KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((a) => Math.min(a + 1, shown.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((a) => Math.max(a - 1, 0))
    } else if (e.key === 'Home') {
      e.preventDefault()
      setActive(0)
    } else if (e.key === 'End') {
      e.preventDefault()
      setActive(shown.length - 1)
    } else if (e.key === 'Enter') {
      e.preventDefault()
      pick(shown[active])
    } else if (e.key === 'Escape') {
      e.preventDefault()
      close()
    } else if (e.key === 'Tab') {
      close(false)
    }
  }

  const height = size === 'sm' ? 'h-8 text-small' : 'h-10 text-general'
  return (
    <>
      <button
        ref={trigger}
        type="button"
        disabled={disabled}
        aria-label={label}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? `${id}-list` : undefined}
        onClick={() => (open ? close() : show())}
        onKeyDown={(e) => {
          if (!open && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
            e.preventDefault()
            show()
          } else if (open) keys(e)
        }}
        className={`flex w-full items-center gap-2 rounded-md border bg-surface px-3 text-left transition outline-none disabled:cursor-not-allowed disabled:bg-surface-disabled disabled:text-disabled ${height} ${
          open ? 'border-focus ring-2 ring-primary-100' : 'border-line hover:border-neutral-300 focus-visible:border-focus focus-visible:ring-2 focus-visible:ring-primary-100'
        } ${className}`}
      >
        <span className={`min-w-0 flex-1 truncate ${chosen ? 'text-heading' : 'text-disabled'}`}>{chosen?.label ?? placeholder}</span>
        {chosen?.hint && <span className="shrink-0 text-small text-muted tabular-nums">{chosen.hint}</span>}
        <ChevronsUpDown size={14} className="shrink-0 text-neutral-400" aria-hidden />
      </button>

      {open && place && createPortal(
        <div
          id={`${id}-pop`}
          style={{ left: place.left, width: place.width, top: place.top, bottom: place.bottom, maxHeight: place.maxHeight }}
          className="fixed z-50 flex flex-col overflow-hidden rounded-md border border-line bg-surface shadow-high"
        >
          {searchable && (
            <div className="flex items-center gap-2 border-b border-divider px-3">
              <Search size={14} className="shrink-0 text-neutral-400" aria-hidden />
              <input
                autoFocus
                role="combobox"
                aria-expanded="true"
                aria-controls={`${id}-list`}
                aria-activedescendant={shown[active] ? `${id}-opt-${active}` : undefined}
                aria-autocomplete="list"
                value={query}
                placeholder={searchPlaceholder}
                onChange={(e) => {
                  setQuery(e.target.value)
                  setActive(0)
                }}
                onKeyDown={keys}
                className="h-10 w-full bg-transparent text-general text-heading outline-none placeholder:text-disabled"
              />
            </div>
          )}
          <ul
            ref={list}
            id={`${id}-list`}
            role="listbox"
            tabIndex={searchable ? -1 : 0}
            aria-label={label}
            onKeyDown={searchable ? undefined : keys}
            // Without a search box the list takes the keyboard itself.
            autoFocus={!searchable}
            className="min-h-0 flex-1 overflow-y-auto py-1 outline-none"
          >
            {shown.length === 0 && <li className="px-3 py-6 text-center text-small text-muted">No match for “{query}”</li>}
            {shown.map((o, i) => {
              const selected = o.value === value
              return (
                <li
                  key={o.value || '__empty'}
                  id={`${id}-opt-${i}`}
                  data-index={i}
                  role="option"
                  aria-selected={selected}
                  onMouseMove={() => setActive(i)}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => pick(o)}
                  className={`flex cursor-pointer items-start gap-2 px-3 py-1.5 text-general ${i === active ? 'bg-neutral-100' : ''} ${selected ? 'font-medium text-heading' : 'text-body'}`}
                >
                  <Check size={14} className={`mt-1 shrink-0 ${selected ? 'text-action' : 'invisible'}`} aria-hidden />
                  <span className="min-w-0 flex-1 break-words">{o.label}</span>
                  {o.hint && <span className="shrink-0 pt-px text-small text-muted tabular-nums">{o.hint}</span>}
                </li>
              )
            })}
          </ul>
          {searchable && (
            <div className="border-t border-divider px-3 py-1.5 text-tiny text-muted">
              {shown.length} of {options.length} · ↑↓ to move, Enter to choose
            </div>
          )}
        </div>,
        document.body,
      )}
    </>
  )
}
