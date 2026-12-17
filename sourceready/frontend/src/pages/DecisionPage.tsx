import { CircleCheck, CircleX, Minus, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { PRIMARY, SECONDARY } from '../components/buttons'
import Steps from '../components/Steps'
import { Panel, SectionTitle, StateMessage } from '../components/ui'
import { useJourney, type Journey } from '../lib/journey'

type Level = 'good' | 'check' | 'bad' | 'todo'
type Part = { step: string; to: string; level: Level; text: string }
const ICONS = {
  good: { icon: CircleCheck, className: 'text-success-600', label: 'Good' },
  check: { icon: TriangleAlert, className: 'text-warning-600', label: 'Check' },
  bad: { icon: CircleX, className: 'text-error-600', label: 'Problem' },
  todo: { icon: Minus, className: 'text-muted', label: 'Not done' },
}

/** Plain rules, so anyone can see why. */
function decide(j: Journey) {
  const h = j.harvest
  const missing = j.missing ?? []
  const parts: Part[] = [
    h
      ? { step: 'Can we collect it?', to: '/harvest', level: h.result === 'easy' && !h.needs_approval ? 'good' : h.result === 'blocked' || h.result === 'wrong_page' ? 'bad' : 'check', text: h.reason }
      : { step: 'Can we collect it?', to: '/harvest', level: 'todo', text: 'Not checked. The file was added by hand.' },
    j.columns
      ? { step: 'Does it fit our columns?', to: '/mapping', level: missing.length === 0 ? 'good' : missing.length > 2 ? 'bad' : 'check', text: missing.length ? `It has no ${missing.join(' or ').toLowerCase()}.` : 'All our key columns are there.' }
      : { step: 'Does it fit our columns?', to: '/mapping', level: 'todo', text: 'Not mapped yet.' },
    j.value
      ? { step: 'What does it add?', to: '/value', level: j.value.value === 'high' ? 'good' : j.value.value === 'medium' ? 'check' : 'bad', text: j.value.reason }
      : { step: 'What does it add?', to: '/value', level: 'todo', text: 'Not compared yet.' },
  ]
  const [collect, fit, value] = parts.map((p) => p.level)
  const known = h?.already_collected
  const verdict = known
    ? { label: 'Already in Draup', className: 'bg-neutral-100', text: 'This is not a new source. Use the profiles we have.' }
    : value === 'todo' || fit === 'todo'
      ? { label: 'Not ready yet', className: 'bg-neutral-100', text: 'Finish the steps marked as not done.' }
      : value === 'bad' || fit === 'bad'
        ? { label: 'Skip it', className: 'bg-error-100', text: value === 'bad' ? 'It adds little to what Draup already has.' : 'It is missing too many of our key columns.' }
        : collect === 'bad'
          ? { label: 'Not now', className: 'bg-warning-100', text: 'It would add value, but we are not allowed to collect it yet.' }
          : value === 'good' && h?.needs_approval
            ? { label: 'Add it, once approved', className: 'bg-success-50', text: 'It adds many new people and is easy to collect. Someone must approve collecting it first.' }
            : value === 'good' && collect !== 'todo'
              ? { label: 'Add it', className: 'bg-success-50', text: 'It adds many new people, and we can collect it.' }
              : { label: 'Maybe', className: 'bg-warning-100', text: 'It adds something, but look at the points marked to check.' }
  const next = [
    ...(h?.needs_approval ? ['Get approval to collect it, because the site asks bots not to.'] : []),
    ...(h?.route && !known ? h.route.steps.filter((s) => !/column mapping/i.test(s)) : []),
    ...(missing.length ? [`Decide how to fill ${missing.join(' and ').toLowerCase()}, or accept the gap.`] : []),
    ...(j.value && (j.value.unsure > 0 || j.value.counts_hidden) ? ['Agree how to match people with the same name before loading.'] : []),
    'Read the source’s terms of use.',
  ]
  return { parts, verdict, next, known }
}

export default function DecisionPage() {
  const { journey } = useJourney()
  const [copied, setCopied] = useState('')
  if (!journey) {
    return (
      <div className="space-y-6">
        <h1 className="text-h1 font-medium text-heading">Should we add this source?</h1>
        <Steps />
        <StateMessage>Start by finding a source or checking a link. <Link to="/" className="text-action hover:underline">Find a source</Link></StateMessage>
      </div>
    )
  }
  const { parts, verdict, next, known } = decide(journey)
  const v = journey.value
  const summary = [
    `${journey.name}: ${verdict.label}`, verdict.text, '',
    ...parts.map((p) => `- ${p.step} ${p.text}`),
    ...(v?.counts_hidden ? [`- ${v.new_low_pct}% to ${v.new_high_pct}% of ${v.compared.toLocaleString('en-US')} people could be new.`] : v ? [`- ${v.new.toLocaleString('en-US')} of ${v.compared.toLocaleString('en-US')} people are clearly new (${v.new_low_pct}% to ${v.new_high_pct}% could be new).`] : []),
    ...(journey.url ? ['', `Source: ${journey.url}`] : []), '', 'Next steps', ...next.map((s, i) => `${i + 1}. ${s}`),
  ].join('\n')

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-h1 font-medium text-heading">Should we add this source?</h1>
        <p className="text-muted">The answer from all the steps, in one place.</p>
      </div>
      <Steps />
      <Panel className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-5">
        <span className={`rounded-sm px-4 py-2 text-h1 font-medium text-neutral-800 ${verdict.className}`}>{verdict.label}</span>
        <p className="min-w-60 flex-1 text-h3 text-body">{verdict.text}</p>
      </Panel>
      <section>
        <SectionTitle>Why</SectionTitle>
        <Panel>
          <ul>
            {parts.map((p) => {
              const { icon: Icon, className, label } = ICONS[p.level]
              return (
                <li key={p.step} className="grid grid-cols-[20px_minmax(0,1fr)] gap-x-3 border-t border-divider px-4 py-3 first:border-t-0 sm:grid-cols-[20px_220px_minmax(0,1fr)]">
                  <Icon size={18} role="img" aria-label={label} className={`mt-0.5 ${className}`} />
                  <span className="font-medium text-ink">{p.step}</span>
                  <span className="col-start-2 text-body sm:col-start-3">{p.text} {p.level === 'todo' && <Link to={p.to} className="text-action hover:underline">Do it now</Link>}</span>
                </li>
              )
            })}
          </ul>
        </Panel>
      </section>
      {!known && (
        <section>
          <SectionTitle>Next steps</SectionTitle>
          <Panel className="px-4 py-4"><ol className="list-decimal space-y-1 pl-5 text-body">{next.map((s) => <li key={s} className="break-words">{s}</li>)}</ol></Panel>
        </section>
      )}
      <div className="flex flex-wrap items-center justify-end gap-3">
        <span className="text-muted" role="status">{copied}</span>
        <button
          type="button"
          className={SECONDARY}
          onClick={() => navigator.clipboard.writeText(summary).then(() => setCopied('Copied'), () => setCopied('Could not copy.'))}
        >
          Copy summary
        </button>
        <Link to="/" className={PRIMARY}>Find another source</Link>
      </div>
    </div>
  )
}
