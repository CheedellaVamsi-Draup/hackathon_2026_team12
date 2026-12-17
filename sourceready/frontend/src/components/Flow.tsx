import { Check, Database, RotateCcw, Sparkles } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useJourney } from '../lib/journey'
import { STEPS } from '../lib/steps'

/** Where the flow stands: which steps are done, which one is open, and the link for each. */
function useFlow() {
  const { journey, clear } = useJourney()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const done = [!!journey, !!journey?.harvest, !!journey?.columns, !!journey?.value, false]
  const current = Math.max(0, STEPS.findIndex((s) => s.to === pathname))
  // A live check is in the address bar, so going back shows it again.
  const harvest = journey?.example
    ? `/harvest?example=${encodeURIComponent(journey.example)}`
    : journey?.url
      ? `/harvest?url=${encodeURIComponent(journey.url)}`
      : '/harvest'
  const links = STEPS.map((s) => (s.to === '/harvest' ? harvest : s.to))
  const finished = done.filter(Boolean).length
  const startOver = () => {
    clear()
    navigate('/')
  }
  return { journey, done, current, links, finished, startOver, onFlow: STEPS.some((s) => s.to === pathname) }
}

function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <Link to="/" className="flex items-center gap-3" aria-label="SourceReady, start">
      <span className={`flex shrink-0 items-center justify-center rounded-md bg-linear-to-br from-primary-400 to-secondary-500 text-surface shadow-mid ${compact ? 'size-8' : 'size-10'}`}>
        <Sparkles size={compact ? 16 : 20} aria-hidden />
      </span>
      <span className="min-w-0">
        <span className="block font-display text-h3 font-extrabold tracking-tight text-heading">SourceReady</span>
        {!compact && <span className="block text-small text-muted">Is this source worth adding?</span>}
      </span>
    </Link>
  )
}

/** The flow down the left side on wide screens: every step, its state, and the source in hand. */
export function FlowRail() {
  const { journey, done, current, links, finished, startOver, onFlow } = useFlow()
  return (
    <aside className="sticky top-8 hidden max-h-[calc(100vh-4rem)] w-64 shrink-0 flex-col gap-6 overflow-y-auto pb-2 xl:flex">
      <Brand />

      <nav aria-label="Steps" className="rounded-xl border border-line/80 bg-surface/80 p-3 shadow-low backdrop-blur">
        <div className="px-2 pt-1 pb-3">
          <div className="flex items-center justify-between text-small">
            <span className="font-semibold text-heading">Your progress</span>
            <span className="text-muted">{finished} of {STEPS.length - 1} done</span>
          </div>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-primary-50">
            <div className="h-full rounded-full bg-linear-to-r from-primary-400 to-secondary-500 transition-all duration-500" style={{ width: `${(100 * finished) / (STEPS.length - 1)}%` }} />
          </div>
        </div>
        <ol>
          {STEPS.map((step, i) => {
            const active = onFlow && i === current
            const isDone = done[i] && !active
            const Icon = step.icon
            return (
              <li key={step.label} className="relative">
                {i < STEPS.length - 1 && (
                  <span
                    aria-hidden
                    className={`absolute top-12 bottom-0 left-[1.6rem] w-0.5 -translate-x-1/2 rounded-full ${done[i] ? 'bg-linear-to-b from-primary-300 to-secondary-200' : 'bg-neutral-100'}`}
                  />
                )}
                <Link
                  to={links[i]}
                  aria-current={active ? 'step' : undefined}
                  className={`group relative flex items-center gap-3 rounded-lg px-2 py-2.5 transition ${active ? 'bg-linear-to-r from-primary-50 to-secondary-50 shadow-low' : 'hover:bg-surface-hover'}`}
                >
                  <span
                    className={`flex size-9 shrink-0 items-center justify-center rounded-full border-2 transition ${
                      active
                        ? 'border-transparent bg-linear-to-br from-primary-500 to-secondary-500 text-surface shadow-mid'
                        : isDone
                          ? 'border-success-100 bg-success-50 text-success-600'
                          : 'border-line bg-surface text-neutral-400 group-hover:border-primary-200 group-hover:text-action'
                    }`}
                  >
                    {isDone ? <Check size={16} strokeWidth={3} aria-label="done" /> : <Icon size={16} aria-hidden />}
                  </span>
                  <span className="min-w-0">
                    <span className={`block text-general font-semibold ${active ? 'text-action' : 'text-heading'}`}>{step.label}</span>
                    <span className="block truncate text-small text-muted">{step.hint}</span>
                  </span>
                </Link>
              </li>
            )
          })}
        </ol>
      </nav>

      {journey && <SourceCard name={journey.name} note={journey.sample?.note} onStartOver={startOver} />}
    </aside>
  )
}

function SourceCard({ name, note, onStartOver }: { name: string; note?: string; onStartOver: () => void }) {
  return (
    <div className="rounded-xl border border-line/80 bg-surface/80 p-4 shadow-low backdrop-blur">
      <div className="flex items-start gap-3">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-information-50 text-information-600">
          <Database size={17} aria-hidden />
        </span>
        <div className="min-w-0">
          <div className="text-tiny font-semibold tracking-wider text-muted uppercase">Source in hand</div>
          <div className="font-semibold break-all text-heading">{name}</div>
          {note && <div className="mt-0.5 text-small text-muted">{note}</div>}
        </div>
      </div>
      <button
        type="button"
        onClick={onStartOver}
        className="mt-3 inline-flex items-center gap-1.5 rounded-full px-2 py-1 text-small font-semibold text-action transition hover:bg-primary-50"
      >
        <RotateCcw size={13} aria-hidden /> Start over
      </button>
    </div>
  )
}

/** The same flow on narrow screens: a compact strip of steps above the page. */
export function FlowBar() {
  const { journey, done, current, links, startOver, onFlow } = useFlow()
  return (
    <div className="mb-6 space-y-3 xl:hidden">
      <div className="flex items-center justify-between gap-3">
        <Brand compact />
        {journey && (
          <button type="button" onClick={startOver} className="inline-flex items-center gap-1.5 rounded-full px-2 py-1 text-small font-semibold text-action hover:bg-primary-50">
            <RotateCcw size={13} aria-hidden /> Start over
          </button>
        )}
      </div>
      <nav aria-label="Steps" className="rounded-xl border border-line/80 bg-surface/90 p-2 shadow-low">
        <ol className="flex items-center">
          {STEPS.map((step, i) => {
            const active = onFlow && i === current
            const isDone = done[i] && !active
            return (
              <li key={step.label} className="flex flex-1 items-center last:flex-none">
                <Link
                  to={links[i]}
                  aria-current={active ? 'step' : undefined}
                  aria-label={`Step ${i + 1}: ${step.label}`}
                  className={`flex shrink-0 items-center gap-2 rounded-full p-0.5 pr-0.5 transition md:pr-3 ${active ? 'md:bg-primary-50' : 'hover:bg-surface-hover'}`}
                >
                  <span
                    className={`flex size-8 shrink-0 items-center justify-center rounded-full text-small font-bold ${
                      active
                        ? 'bg-linear-to-br from-primary-500 to-secondary-500 text-surface shadow-mid'
                        : isDone
                          ? 'bg-success-50 text-success-600'
                          : 'bg-neutral-50 text-neutral-500'
                    }`}
                  >
                    {isDone ? <Check size={14} strokeWidth={3} aria-hidden /> : i + 1}
                  </span>
                  <span className={`hidden text-small font-semibold whitespace-nowrap md:inline ${active ? 'text-action' : 'text-body'}`}>{step.label}</span>
                </Link>
                {i < STEPS.length - 1 && <span aria-hidden className={`mx-1 h-0.5 min-w-2 flex-1 rounded-full ${done[i] ? 'bg-primary-200' : 'bg-neutral-100'}`} />}
              </li>
            )
          })}
        </ol>
        {onFlow && <div className="px-1 pt-2 text-small md:hidden"><span className="font-semibold text-action">{STEPS[current].label}</span> <span className="text-muted">· {STEPS[current].hint}</span></div>}
      </nav>
    </div>
  )
}
