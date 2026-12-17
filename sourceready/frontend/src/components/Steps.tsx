import { NavLink } from 'react-router-dom'
import { Panel } from './ui'

// Add a `to` when a step's screen exists.
const STEPS: { label: string; to?: string }[] = [
  { label: 'Harvestability', to: '/' },
  { label: 'Column mapping', to: '/mapping' },
  { label: 'Value addition' },
  { label: 'Recommendation' },
]

export default function Steps() {
  return (
    <Panel className="px-4 py-3">
      <nav aria-label="Steps" className="flex flex-wrap gap-x-8 gap-y-2">
        {STEPS.map(({ label, to }, i) =>
          to ? (
            <NavLink key={label} to={to} end className={({ isActive }) => (isActive ? 'font-medium text-action' : 'text-body hover:text-action')}>
              {i + 1}. {label}
            </NavLink>
          ) : (
            <span key={label} className="text-muted">
              {i + 1}. {label} <span className="text-small">(coming soon)</span>
            </span>
          ),
        )}
      </nav>
    </Panel>
  )
}
