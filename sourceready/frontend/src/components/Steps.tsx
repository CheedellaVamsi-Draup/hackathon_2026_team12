import { NavLink, useNavigate } from 'react-router-dom'
import { useJourney } from '../lib/journey'
import { Panel, Tag } from './ui'

const STEPS = [
  { label: 'Find a source', to: '/' },
  { label: 'Harvestability', to: '/harvest' },
  { label: 'Column mapping', to: '/mapping' },
  { label: 'Value addition', to: '/value' },
  { label: 'Decision', to: '/decision' },
]

/** The steps, and the source that is carried through them. */
export default function Steps() {
  const { journey, clear } = useJourney()
  const navigate = useNavigate()
  const done = [false, !!journey?.harvest, !!journey?.columns, !!journey?.value, false]
  // A live check is in the address bar, so going back shows it again.
  const harvest = journey?.example ? `/harvest?example=${encodeURIComponent(journey.example)}` : journey?.url ? `/harvest?url=${encodeURIComponent(journey.url)}` : '/harvest'

  return (
    <Panel>
      <nav aria-label="Steps" className="flex flex-wrap gap-x-8 gap-y-2 px-4 py-3">
        {STEPS.map(({ label, to }, i) => (
          <NavLink key={label} to={to === '/harvest' ? harvest : to} end className={({ isActive }) => (isActive ? 'font-medium text-action' : 'text-body hover:text-action')}>
            {i + 1}. {label} {done[i] && <span className="text-success-600" aria-label="done">✓</span>}
          </NavLink>
        ))}
      </nav>
      {journey && (
        <div className="flex flex-wrap items-center gap-2 border-t border-divider px-4 py-2 text-general">
          <span className="text-muted">Source</span>
          <span className="font-medium break-all text-ink">{journey.name}</span>
          {journey.sample && <Tag>{journey.sample.note}</Tag>}
          <button
            type="button"
            className="ml-auto text-action hover:underline"
            onClick={() => {
              clear()
              navigate('/')
            }}
          >
            Start over
          </button>
        </div>
      )}
    </Panel>
  )
}
