import { ArrowRight, Check, CircleCheck, CircleX, Copy, Minus, Radar, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { PRIMARY, SECONDARY } from '../components/buttons'
import { NextBar, PageHeader, Panel, SectionTitle, StateMessage } from '../components/ui'
import { useJourney, type Journey } from '../lib/journey'

type Level = 'good' | 'check' | 'bad' | 'todo'
type Part = { step: string; to: string; level: Level; text: string }
const ICONS = {
  good: { icon: CircleCheck, className: 'bg-success-50 text-success-600', label: 'Good' },
  check: { icon: TriangleAlert, className: 'bg-warning-50 text-warning-600', label: 'Check' },
  bad: { icon: CircleX, className: 'bg-error-50 text-error-600', label: 'Problem' },
  todo: { icon: Minus, className: 'bg-neutral-50 text-muted', label: 'Not done' },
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
    ? { label: 'Already in Draup', className: 'border-line bg-neutral-50 text-neutral-700', text: 'This is not a new source. Use the profiles we have.' }
    : value === 'todo' || fit === 'todo'
      ? { label: 'Not ready yet', className: 'border-line bg-neutral-50 text-neutral-700', text: 'Finish the steps marked as not done.' }
      : value === 'bad' || fit === 'bad'
        ? { label: 'Skip it', className: 'border-error-100 bg-error-50 text-error-600', text: value === 'bad' ? 'It adds little to what Draup already has.' : 'It is missing too many of our key columns.' }
        : collect === 'bad'
          ? { label: 'Not now', className: 'border-warning-100 bg-warning-50 text-warning-600', text: 'It would add value, but we are not allowed to collect it yet.' }
          : value === 'good' && h?.needs_approval
            ? { label: 'Add it, once approved', className: 'border-success-100 bg-success-50 text-success-600', text: 'It adds many new people and is easy to collect. Someone must approve collecting it first.' }
            : value === 'good' && collect !== 'todo'
              ? { label: 'Add it', className: 'border-success-100 bg-success-50 text-success-600', text: 'It adds many new people, and we can collect it.' }
              : { label: 'Maybe', className: 'border-warning-100 bg-warning-50 text-warning-600', text: 'It adds something, but look at the points marked to check.' }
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
      <div className="space-y-8">
        <PageHeader step={5} title="Should we add this source?">The answer from all the steps, in one place.</PageHeader>
        <StateMessage>Start by finding a source or checking a link. <Link to="/" className="font-semibold text-action hover:underline">Find a source</Link></StateMessage>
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
    <div className="space-y-8">
      <PageHeader step={5} title="Should we add this source?">The answer from all the steps, in one place.</PageHeader>
      <Panel className="relative animate-rise overflow-hidden p-6 sm:p-8">
        <div aria-hidden className="pointer-events-none absolute -top-20 -right-10 size-72 rounded-full bg-linear-to-br from-primary-100 to-secondary-100 opacity-70 blur-3xl" />
        <div className="relative space-y-3">
          <div className="text-small font-semibold tracking-wider text-muted uppercase">Verdict for {journey.name}</div>
          <span className={`inline-flex items-center rounded-full border px-5 py-2 font-display text-h1 font-extrabold ${verdict.className}`}>{verdict.label}</span>
          <p className="max-w-2xl text-h3 font-normal text-ink">{verdict.text}</p>
        </div>
      </Panel>
      <section>
        <SectionTitle>Why</SectionTitle>
        <div className="grid gap-3 md:grid-cols-3">
          {parts.map((p) => {
            const { icon: Icon, className, label } = ICONS[p.level]
            return (
              <Panel key={p.step} className="flex flex-col gap-3 p-5 transition hover:-translate-y-0.5 hover:shadow-mid">
                <div className="flex items-center gap-3">
                  <span className={`flex size-9 shrink-0 items-center justify-center rounded-full ${className}`}><Icon size={18} role="img" aria-label={label} /></span>
                  <span className="font-semibold text-ink">{p.step}</span>
                </div>
                <p className="text-body">{p.text}</p>
                {p.level === 'todo' && <Link to={p.to} className="mt-auto inline-flex items-center gap-1 font-semibold text-action hover:underline">Do it now <ArrowRight size={14} aria-hidden /></Link>}
              </Panel>
            )
          })}
        </div>
      </section>
      {!known && (
        <section>
          <SectionTitle>Next steps</SectionTitle>
          <Panel className="p-5">
            <ol className="space-y-3">
              {next.map((s, i) => (
                <li key={s} className="flex gap-3 break-words text-body">
                  <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-linear-to-br from-primary-100 to-secondary-100 text-small font-bold text-action">{i + 1}</span>
                  <span className="pt-0.5">{s}</span>
                </li>
              ))}
            </ol>
          </Panel>
        </section>
      )}
      <NextBar>
        <p className="flex flex-1 basis-60 items-center gap-2 text-body">
          <span className="flex size-7 items-center justify-center rounded-full bg-success-50 text-success-600"><Check size={15} strokeWidth={3} aria-hidden /></span>
          All done. Share the summary, or look at another source.
        </p>
        <span className="text-muted" role="status">{copied}</span>
        <button
          type="button"
          className={SECONDARY}
          onClick={() => navigator.clipboard.writeText(summary).then(() => setCopied('Copied'), () => setCopied('Could not copy.'))}
        >
          <Copy size={14} aria-hidden /> Copy summary
        </button>
        <Link to="/" className={PRIMARY}><Radar size={16} aria-hidden /> Find another source</Link>
      </NextBar>
    </div>
  )
}
