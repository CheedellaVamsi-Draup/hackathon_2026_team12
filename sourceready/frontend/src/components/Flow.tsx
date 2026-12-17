import { Check, RotateCcw } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useJourney } from '../lib/journey'
import { STEPS } from '../lib/steps'

/** Where the flow stands: which steps are done, which one is open, and the link for each. */
function useFlow() {
  const { journey, clear } = useJourney()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const done = [!!journey, !!journey?.harvest, !!journey?.columns, false]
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
    <Link to="/" className="flex items-center gap-2.5" aria-label="SourceReady, start">
      <span className="flex size-7 shrink-0 items-center justify-center rounded-md bg-heading text-tiny font-bold tracking-tight text-surface" aria-hidden>SR</span>
      <span className="min-w-0">
        <span className="block text-h3 font-semibold tracking-tight text-heading">SourceReady</span>
        {!compact && <span className="block text-small text-muted">Is this source worth adding?</span>}
      </span>
    </Link>
  )
}

/** The number or tick in a step's marker. */
function Marker({ n, active, done }: { n: number; active: boolean; done: boolean }) {
  return (
    <span
      className={`flex size-6 shrink-0 items-center justify-center rounded-full border text-tiny font-semibold tabular-nums ${
        active ? 'border-action bg-action text-surface' : done ? 'border-success-500 bg-success-500 text-surface' : 'border-neutral-300 bg-surface text-muted'
      }`}
    >
      {done ? <Check size={12} strokeWidth={3} aria-label="done" /> : n}
    </span>
  )
}

/** The flow down the left side on wide screens: every step, its state, and the source in hand. */
export function FlowRail() {
  const { journey, done, current, links, finished, startOver, onFlow } = useFlow()
  return (
    <aside className="sticky top-8 hidden max-h-[calc(100vh-4rem)] w-60 shrink-0 flex-col gap-6 overflow-y-auto pb-2 xl:flex">
      <Brand />

      <nav aria-label="Steps" className="space-y-3">
        <div className="flex items-center justify-between px-1 text-small">
          <span className="font-medium text-heading">Progress</span>
          <span className="text-muted tabular-nums">{finished} of {STEPS.length - 1}</span>
        </div>
        <div className="mx-1 h-1 overflow-hidden rounded-full bg-neutral-200">
          <div className="h-full rounded-full bg-action transition-all duration-500" style={{ width: `${(100 * finished) / (STEPS.length - 1)}%` }} />
        </div>
        <ol className="space-y-0.5">
          {STEPS.map((step, i) => {
            const active = onFlow && i === current
            const isDone = done[i] && !active
            return (
              <li key={step.label} className="relative">
                {i < STEPS.length - 1 && <span aria-hidden className="absolute top-9 bottom-[-0.375rem] left-[1.125rem] w-px bg-neutral-200" />}
                <Link
                  to={links[i]}
                  aria-current={active ? 'step' : undefined}
                  className={`relative flex items-start gap-3 rounded-md px-1.5 py-2 transition-colors ${active ? 'bg-surface shadow-low ring-1 ring-line' : 'hover:bg-neutral-100'}`}
                >
                  <Marker n={i + 1} active={active} done={isDone} />
                  <span className="min-w-0">
                    <span className={`block text-general font-medium ${active ? 'text-heading' : 'text-body'}`}>{step.label}</span>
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
    <div className="rounded-lg border border-line bg-surface p-3.5">
      <div className="text-tiny font-medium tracking-wide text-muted uppercase">Source in hand</div>
      <div className="mt-0.5 font-medium break-words text-heading">{name}</div>
      {note && <div className="mt-0.5 text-small text-muted">{note}</div>}
      <button
        type="button"
        onClick={onStartOver}
        className="mt-2.5 inline-flex items-center gap-1.5 text-small font-medium text-muted transition-colors hover:text-heading"
      >
        <RotateCcw size={12} aria-hidden /> Start over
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
          <button type="button" onClick={startOver} className="inline-flex items-center gap-1.5 text-small font-medium text-muted hover:text-heading">
            <RotateCcw size={12} aria-hidden /> Start over
          </button>
        )}
      </div>
      <nav aria-label="Steps" className="rounded-lg border border-line bg-surface px-3 py-2.5">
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
                  className="flex shrink-0 items-center gap-2"
                >
                  <Marker n={i + 1} active={active} done={isDone} />
                  <span className={`hidden text-small whitespace-nowrap md:inline ${active ? 'font-medium text-heading' : 'text-muted'}`}>{step.label}</span>
                </Link>
                {i < STEPS.length - 1 && <span aria-hidden className={`mx-2 h-px min-w-2 flex-1 ${done[i] ? 'bg-success-500' : 'bg-neutral-200'}`} />}
              </li>
            )
          })}
        </ol>
        {onFlow && <div className="pt-2 text-small md:hidden"><span className="font-medium text-heading">{STEPS[current].label}</span> <span className="text-muted">· {STEPS[current].hint}</span></div>}
      </nav>
    </div>
  )
}
