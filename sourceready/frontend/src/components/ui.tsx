import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

// Small building blocks that copy the look of ADS components on the Draup platform.

/** White bordered card, as in the platform's widget blocks. */
export function Panel({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-sm border border-divider bg-surface ${className}`}>{children}</div>
}

/** Section heading above a panel ("Headline numbers"). */
export function SectionTitle({ children }: { children: ReactNode }) {
  return <h2 className="mb-2 text-h3 font-medium text-ink-strong">{children}</h2>
}

/** ADS TagStandard, bordered. */
export function Tag({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex h-6 items-center rounded-sm border border-line bg-neutral-50 px-2 text-small text-body">
      {children}
    </span>
  )
}

const TONES = {
  green: 'bg-success-50 text-success-500',
  red: 'bg-error-50 text-error-500',
  orange: 'bg-warning-50 text-warning-500',
  yellow: 'bg-spot-yellow-bg text-spot-yellow',
  indigo: 'bg-information-50 text-information-500',
} as const

export type Metric = {
  label: string
  value: string
  icon: LucideIcon
  tone: keyof typeof TONES
}

/** The platform's KeyMetrics block: a row of headline numbers with spot icons. */
export function KeyMetrics({ title, metrics }: { title: string; metrics: Metric[] }) {
  return (
    <section>
      <SectionTitle>{title}</SectionTitle>
      <Panel className="grid grid-cols-2 gap-4 p-4 lg:grid-cols-4">
        {metrics.map(({ label, value, icon: Icon, tone }) => (
          <div key={label} className="flex items-start gap-3">
            <span className={`flex size-8 shrink-0 items-center justify-center rounded-sm ${TONES[tone]}`}>
              <Icon size={18} />
            </span>
            <div className="min-w-0">
              <div className="break-words text-h3 font-normal sm:text-h1 text-ink-strong">{value}</div>
              <div className="text-general text-ink">{label}</div>
            </div>
          </div>
        ))}
      </Panel>
    </section>
  )
}

/** Centered message for loading, empty and error states. */
export function StateMessage({ children, tone = 'muted' }: { children: ReactNode; tone?: 'muted' | 'error' }) {
  return (
    <Panel className={`px-4 py-10 text-center ${tone === 'error' ? 'text-error-600' : 'text-muted'}`}>
      {children}
    </Panel>
  )
}
