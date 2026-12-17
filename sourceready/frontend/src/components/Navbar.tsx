import { CircleHelp, Menu, Search, Sparkle, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { NavLink, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import Logo from './Logo'

// The top navigation of the Draup platform (ADS Navbar): logo, tabs, search, AI, help, avatar.
const NAV_TABS: { to: string; label: string; end?: boolean; beta?: boolean; also?: string[] }[] = [
  { to: '/', label: 'SourceReady', end: true, also: ['/harvest', '/mapping', '/value', '/decision'] },
]

const USER_INITIALS = 'HT'

export default function Navbar() {
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const [menuOpen, setMenuOpen] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  // The search box drives the company list through ?q=, so a search is shareable.
  const query = location.pathname === '/companies' ? (params.get('q') ?? '') : ''

  const search = (value: string) => {
    navigate(
      { pathname: '/companies', search: value ? `?q=${encodeURIComponent(value)}` : '' },
      { replace: location.pathname === '/companies' },
    )
  }

  // Cmd+K / Ctrl+K focuses the search box, as in the platform.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        inputRef.current?.focus()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <header className="sticky top-0 z-20 bg-surface shadow-low">
      <nav className="flex h-12 items-center justify-between gap-4 px-4">
        <div className="flex h-full min-w-0 items-center gap-4">
          <button
            type="button"
            aria-label={menuOpen ? 'Close menu' : 'Open menu'}
            onClick={() => setMenuOpen((open) => !open)}
            className="rounded-sm p-0.5 text-neutral-700 hover:bg-surface-hover hover:text-action md:hidden"
          >
            {menuOpen ? <X size={22} /> : <Menu size={22} />}
          </button>
          <NavLink to="/" aria-label="Home" className="shrink-0">
            <Logo />
          </NavLink>
          <ul className="hidden h-full items-stretch md:flex">
            {NAV_TABS.map((tab) => (
              <li key={tab.to}>
                <NavLink to={tab.to} end={tab.end} className="relative flex h-full items-center px-1">
                  {({ isActive: exact }) => {
                    const isActive = exact || tab.also?.includes(location.pathname)
                    return (
                    <>
                      <span
                        className={`rounded-sm px-2 py-1 text-general ${
                          isActive ? 'text-action' : 'text-body hover:bg-surface-hover'
                        }`}
                      >
                        {tab.label}
                        {tab.beta && <sup className="ml-0.5 text-tiny text-action">β</sup>}
                      </span>
                      {isActive && <span className="absolute inset-x-0 bottom-0 h-px bg-action" />}
                      </>
                    )
                  }}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>

        <div className="flex min-w-0 items-center gap-4">
          <label className="flex h-9 min-w-0 flex-1 items-center gap-2 rounded-sm bg-nav-search px-2 sm:w-[180px] sm:flex-none">
            <Search size={18} className="shrink-0 text-neutral-700" />
            <input
              ref={inputRef}
              value={query}
              onChange={(e) => search(e.target.value)}
              placeholder="Search Draup"
              className="w-full min-w-0 bg-transparent text-general text-body outline-none placeholder:text-disabled"
            />
            <kbd className="hidden shrink-0 font-sans text-small text-disabled sm:inline">⌘K</kbd>
          </label>
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              aria-label="Ask the agent"
              onClick={() => navigate('/agent')}
              className="rounded-sm text-neutral-700 hover:text-action"
            >
              <Sparkle size={22} />
            </button>
            <button type="button" aria-label="Help" className="hidden rounded-sm text-neutral-700 hover:text-action sm:block">
              <CircleHelp size={22} />
            </button>
            <span className="flex size-6 items-center justify-center rounded-full bg-secondary-50 text-[0.675rem] font-medium text-secondary-500">
              {USER_INITIALS}
            </span>
          </div>
        </div>
      </nav>

      {menuOpen && (
        <ul className="border-t border-line bg-surface py-2 md:hidden">
          {NAV_TABS.map((tab) => (
            <li key={tab.to}>
              <NavLink
                to={tab.to}
                end={tab.end}
                onClick={() => setMenuOpen(false)}
                className={({ isActive }) =>
                  `block px-4 py-2 text-general ${isActive ? 'bg-surface-hover text-action' : 'text-body'}`
                }
              >
                {tab.label}
                {tab.beta && <sup className="ml-0.5 text-tiny text-action">β</sup>}
              </NavLink>
            </li>
          ))}
        </ul>
      )}
    </header>
  )
}
