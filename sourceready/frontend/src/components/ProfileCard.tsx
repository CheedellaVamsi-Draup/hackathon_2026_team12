import { BadgeCheck, Briefcase, GraduationCap, MapPin, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import type { ValueCard } from '../lib/types'
import { Panel, Tag } from './ui'

const DOTS = { source: 'bg-action', draup: 'bg-success-500' }
type From = keyof typeof DOTS

/** An example of a profile made from this source. The dots say where each detail comes from. */
export default function ProfileCard({ card, invented }: { card: ValueCard; invented: boolean }) {
  const initials = card.name.split(/\s+/).filter(Boolean).map((w) => w[0]).filter((_, i, all) => i === 0 || i === all.length - 1).join('').toUpperCase()
  const missing = [
    !card.company && 'Current company',
    card.skills.length === 0 && 'Skills',
    !card.education && 'Education',
    !card.location && 'Location',
  ].filter(Boolean)
  return (
    <Panel className="overflow-hidden">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-divider bg-neutral-50/60 px-5 py-2.5 text-small font-medium text-body">
        <Tag>{invented ? 'Example, invented person' : 'Example from the sample'}</Tag>
        <span className="flex items-center gap-2"><Dot from="source" /> From this source</span>
        <span className="flex items-center gap-2"><Dot from="draup" /> Added by Draup</span>
      </div>
      <div className="flex gap-4 bg-linear-to-r from-primary-50 via-surface to-secondary-50 px-5 py-5">
        <span className="flex size-16 shrink-0 items-center justify-center rounded-full bg-linear-to-br from-primary-400 to-secondary-500 font-display text-h2 font-bold text-surface shadow-mid ring-4 ring-surface" aria-hidden>{initials}</span>
        <div className="min-w-0 space-y-1">
          <div className="flex items-center gap-2 font-display text-h2 font-bold text-heading">{card.name} <Dot from="source" /></div>
          {card.title && <Line icon={Briefcase} from="source">{card.title}{card.company && ` at ${card.company}`}</Line>}
          {card.location && <Line icon={MapPin} from="source">{card.location}</Line>}
          {card.education && <Line icon={GraduationCap} from="source">{card.education}</Line>}
        </div>
      </div>
      <dl className="grid gap-5 border-t border-divider px-5 py-5 sm:grid-cols-2">
        {card.job_family && <Detail label="Job family" from="draup">{card.job_family}</Detail>}
        {card.job_role && <Detail label="Job role" from="draup">{card.job_role}</Detail>}
        {card.licence_number && (
          <Detail label="Licence" from="source">
            <span className="flex items-start gap-2">
              <BadgeCheck size={18} className="mt-0.5 shrink-0 text-success-600" aria-hidden />
              <span>{card.licence || 'Licence'}, number {card.licence_number}{card.licence_expires && `, expires ${card.licence_expires.trim()}`}</span>
            </span>
          </Detail>
        )}
        {card.skills.length > 0 && (
          <Detail label="Skills" from="source"><span className="flex flex-wrap gap-2">{card.skills.map((s) => <Tag key={s}>{s}</Tag>)}</span></Detail>
        )}
      </dl>
      {missing.length > 0 && <p className="border-t border-divider bg-neutral-50/60 px-5 py-3 text-body"><span className="text-muted">Would be empty</span> {missing.join(', ')}</p>}
    </Panel>
  )
}

function Dot({ from }: { from: From }) {
  return <span role="img" aria-label={from === 'source' ? 'From this source' : 'Added by Draup'} className={`inline-block size-2 shrink-0 rounded-full ${DOTS[from]}`} />
}

function Line({ icon: Icon, from, children }: { icon: LucideIcon; from: From; children: ReactNode }) {
  return <div className="flex items-center gap-2 text-body"><Icon size={16} className="shrink-0 text-muted" aria-hidden /> {children} <Dot from={from} /></div>
}

function Detail({ label, from, children }: { label: string; from: From; children: ReactNode }) {
  return (
    <div>
      <dt className="flex items-center gap-2 text-small font-semibold tracking-wide text-muted uppercase">{label} <Dot from={from} /></dt>
      <dd className="mt-1 text-ink">{children}</dd>
    </div>
  )
}
