import { CircleAlert, Info, LoaderCircle, type LucideIcon } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { STEPS } from '../lib/steps'

// Small building blocks shared by every page.

/** White card with a thin border. A `bg-*` in className replaces the white. */
export function Panel({ children, className = '' }: { children: ReactNode; className?: string }) {
  const background = /(^|\s)bg-/.test(className) ? '' : 'bg-surface'
  return <div className={`rounded-lg border border-line shadow-low ${background} ${className}`}>{children}</div>
}

/** The top of each step: where you are in the flow, the question, and what happens here. */
export function PageHeader({ step, title, children, actions }: {
  step: number
  title: string
  children?: ReactNode
  actions?: ReactNode
}) {
  const { label } = STEPS[step - 1]
  return (
    <header className="flex flex-wrap items-end justify-between gap-4 border-b border-line pb-5">
      <div className="min-w-0 space-y-1.5">
        <p className="hidden text-small font-medium text-muted xl:block">
          Step {step} of {STEPS.length} <span className="text-disabled">/</span> {label}
        </p>
        <h1 className="text-h1 font-semibold text-heading sm:text-display">{title}</h1>
        {children && <p className="max-w-2xl text-general text-muted">{children}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  )
}

/** Section heading above a card. */
export function SectionTitle({ children }: { children: ReactNode }) {
  return (
    <h2 className="mb-3 text-h3 font-semibold text-heading">{children}</h2>
  )
}

/** A small label. */
export function Tag({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex min-h-5 items-center rounded-sm border border-line bg-neutral-50 px-1.5 text-small font-medium text-neutral-600">
      {children}
    </span>
  )
}

// Only the small icon beside a metric's label carries its colour.
const TONES = {
  green: 'text-success-600',
  red: 'text-error-600',
  orange: 'text-warning-600',
  yellow: 'text-spot-yellow',
  indigo: 'text-action',
} as const

export type Metric = {
  label: string
  value: string
  icon: LucideIcon
  tone: keyof typeof TONES
  /** Makes the card a button, such as one that shows the items behind the number. */
  onClick?: () => void
  /** A clickable card that is selected now. */
  active?: boolean
}

const CARD = 'flex items-start gap-3 p-4 transition-colors'

/** A row of headline numbers, each on its own small card. `hint` says what clicking a card does. */
export function KeyMetrics({ title, hint, metrics }: { title: string; hint?: string; metrics: Metric[] }) {
  return (
    <section>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <SectionTitle>{title}</SectionTitle>
        {hint && <p className="mb-3 text-small text-muted">{hint}</p>}
      </div>
      <div className={`grid grid-cols-1 gap-3 sm:grid-cols-2 ${metrics.length === 3 ? 'xl:grid-cols-3' : metrics.length > 3 ? 'xl:grid-cols-4' : ''}`}>
        {metrics.map(({ label, value, icon: Icon, tone, onClick, active }) => {
          const body = (
            <>
              <span className="min-w-0 flex-1 space-y-1">
                <span className="flex items-center gap-1.5 text-small font-medium text-muted">
                  <Icon size={14} className={`shrink-0 ${TONES[tone]}`} aria-hidden /> {label}
                </span>
                <span className="block text-h1 font-semibold break-words text-heading tabular-nums">{value}</span>
              </span>
              {onClick && (
                <span className={`text-small font-medium ${active ? 'text-action' : 'text-muted'}`}>{active ? 'Showing' : 'View'}</span>
              )}
            </>
          )
          return onClick ? (
            <button
              key={label}
              type="button"
              aria-pressed={!!active}
              onClick={onClick}
              className={`${CARD} w-full cursor-pointer rounded-lg border text-left shadow-low focus-visible:outline-2 focus-visible:outline-offset-2 ${
                active ? 'border-primary-400 bg-primary-50/50' : 'border-line bg-surface hover:border-neutral-300'
              }`}
            >
              {body}
            </button>
          ) : (
            <Panel key={label} className={CARD}>{body}</Panel>
          )
        })}
      </div>
    </section>
  )
}

/** Seconds since the component appeared, counting up once a second. */
function useElapsed(): number {
  const [start] = useState(() => Date.now())
  const [now, setNow] = useState(start)
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  return Math.floor((now - start) / 1000)
}

function formatElapsed(seconds: number): string {
  return seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${String(seconds % 60).padStart(2, '0')}s`
}

/**
 * A wait we can't measure (an AI call, opening a website): a spinner, a sliding bar and a
 * clock, so the page never looks stuck. `expected` says how long it usually takes;
 * past `slowAfter` seconds a reassurance line appears.
 */
export function LoadingState({ title, detail, expected, slowAfter = 60 }: {
  title: string
  detail?: ReactNode
  expected?: string
  slowAfter?: number
}) {
  const elapsed = useElapsed()
  return (
    <Panel className="px-4 py-10 sm:px-8">
      <div role="status" aria-live="polite" className="mx-auto flex max-w-xl flex-col items-center gap-2.5 text-center">
        <LoaderCircle size={22} className="animate-spin text-muted" aria-hidden />
        <div className="text-h3 font-semibold text-heading">{title}</div>
        {detail && <div className="text-body">{detail}</div>}
        <div className="h-1 w-full max-w-xs overflow-hidden rounded-full bg-neutral-100" aria-hidden>
          <div className="h-full w-2/5 rounded-full bg-action animate-indeterminate" />
        </div>
        <div className="text-small text-muted">
          <span className="font-semibold text-body tabular-nums">{formatElapsed(elapsed)}</span>
          {expected && <> · usually {expected}</>}
        </div>
        {elapsed >= slowAfter && (
          <div className="text-small text-muted">Still working. Larger files and busy moments take longer; keep this page open.</div>
        )}
      </div>
    </Panel>
  )
}

/** Centered message for empty and error states. */
export function StateMessage({ children, tone = 'muted' }: { children: ReactNode; tone?: 'muted' | 'error' }) {
  const error = tone === 'error'
  const Icon = error ? CircleAlert : Info
  return (
    <Panel className={`px-6 py-8 text-center ${error ? 'border-error-100 bg-error-50' : 'border-dashed bg-surface'}`}>
      <div className="mx-auto flex max-w-lg flex-col items-center gap-2">
        <Icon size={20} className={error ? 'text-error-600' : 'text-neutral-400'} aria-hidden />
        <div className={error ? 'text-error-600' : 'text-muted'}>{children}</div>
      </div>
    </Panel>
  )
}

/** The bar at the bottom of a step that moves you on to the next one. */
export function NextBar({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <Panel className={`flex flex-wrap items-center gap-3 px-4 py-3 shadow-mid ${className}`}>
      {children}
    </Panel>
  )
}
