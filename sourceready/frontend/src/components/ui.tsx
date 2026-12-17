import { CircleAlert, LoaderCircle, Sparkles, type LucideIcon } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { STEPS } from '../lib/steps'

// Small building blocks shared by every page.

/** White card with soft corners and a light shadow. A `bg-*` in className replaces the white. */
export function Panel({ children, className = '' }: { children: ReactNode; className?: string }) {
  const background = /(^|\s)bg-/.test(className) ? '' : 'bg-surface'
  return <div className={`rounded-lg border border-line/80 shadow-low ${background} ${className}`}>{children}</div>
}

/** The top of each step: where you are in the flow, the question, and what happens here. */
export function PageHeader({ step, title, children, actions }: {
  step: number
  title: string
  children?: ReactNode
  actions?: ReactNode
}) {
  const { icon: Icon, label } = STEPS[step - 1]
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0 space-y-2">
        <div className="flex items-center gap-2 text-small font-semibold text-action">
          <span className="flex size-7 items-center justify-center rounded-full bg-linear-to-br from-primary-100 to-secondary-100 text-action">
            <Icon size={15} aria-hidden />
          </span>
          <span className="uppercase tracking-wider">Step {step} of {STEPS.length}</span>
          <span className="text-disabled">·</span>
          <span className="text-muted">{label}</span>
        </div>
        <h1 className="text-h1 font-bold text-heading sm:text-display">{title}</h1>
        {children && <p className="max-w-2xl text-h3 font-normal text-muted">{children}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  )
}

/** Section heading above a card. */
export function SectionTitle({ children }: { children: ReactNode }) {
  return (
    <h2 className="mb-3 flex items-center gap-2 text-h3 font-bold text-ink-strong">
      <span className="h-4 w-1 rounded-full bg-linear-to-b from-primary-400 to-secondary-500" aria-hidden />
      {children}
    </h2>
  )
}

/** A small rounded label. */
export function Tag({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex min-h-6 items-center rounded-full border border-line bg-neutral-50 px-2.5 text-small font-medium text-neutral-700">
      {children}
    </span>
  )
}

const TONES = {
  green: 'bg-success-50 text-success-600 ring-success-100',
  red: 'bg-error-50 text-error-600 ring-error-100',
  orange: 'bg-warning-50 text-warning-600 ring-warning-100',
  yellow: 'bg-spot-yellow-bg text-spot-yellow ring-warning-100',
  indigo: 'bg-primary-50 text-action ring-primary-100',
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

const CARD = 'flex items-start gap-3 p-4 transition hover:-translate-y-0.5 hover:shadow-mid'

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
              <span className={`flex size-10 shrink-0 items-center justify-center rounded-md ring-4 ${TONES[tone]}`}>
                <Icon size={20} aria-hidden />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block font-display text-h2 font-bold break-words text-ink-strong sm:text-h1">{value}</span>
                <span className="block text-general text-muted">{label}</span>
              </span>
              {onClick && (
                <span className={`self-center text-small font-semibold ${active ? 'text-action' : 'text-disabled'}`}>{active ? 'Showing' : 'View'}</span>
              )}
            </>
          )
          return onClick ? (
            <button
              key={label}
              type="button"
              aria-pressed={!!active}
              onClick={onClick}
              className={`${CARD} w-full cursor-pointer rounded-lg border bg-surface text-left shadow-low focus-visible:outline-2 focus-visible:outline-offset-2 ${
                active ? 'border-primary-300 ring-4 ring-primary-100' : 'border-line/80 hover:border-primary-200'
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
      <div role="status" aria-live="polite" className="mx-auto flex max-w-xl flex-col items-center gap-3 text-center">
        <span className="relative flex size-16 items-center justify-center">
          <span className="absolute inset-0 rounded-full bg-linear-to-br from-primary-200 to-secondary-200 blur-md animate-glow" aria-hidden />
          <span className="relative flex size-12 items-center justify-center rounded-full bg-surface shadow-mid">
            <LoaderCircle size={26} className="animate-spin text-action" aria-hidden />
          </span>
        </span>
        <div className="text-h3 font-semibold text-heading">{title}</div>
        {detail && <div className="text-body">{detail}</div>}
        <div className="h-1.5 w-full max-w-sm overflow-hidden rounded-full bg-primary-50" aria-hidden>
          <div className="h-full w-2/5 rounded-full bg-linear-to-r from-primary-400 to-secondary-500 animate-indeterminate" />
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
  const Icon = error ? CircleAlert : Sparkles
  return (
    <Panel className={`px-6 py-10 text-center ${error ? 'border-error-100 bg-error-50/60' : 'border-dashed border-primary-200 bg-surface/70'}`}>
      <div className="mx-auto flex max-w-lg flex-col items-center gap-3">
        <span className={`flex size-11 items-center justify-center rounded-full ${error ? 'bg-error-100 text-error-600' : 'bg-linear-to-br from-primary-50 to-secondary-100 text-action'}`}>
          <Icon size={20} aria-hidden />
        </span>
        <div className={error ? 'text-error-600' : 'text-body'}>{children}</div>
      </div>
    </Panel>
  )
}

/** The bar at the bottom of a step that moves you on to the next one. */
export function NextBar({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <Panel className={`flex flex-wrap items-center gap-3 border-primary-100 bg-linear-to-r from-primary-50 via-surface to-secondary-50 px-5 py-4 shadow-mid ${className}`}>
      {children}
    </Panel>
  )
}
