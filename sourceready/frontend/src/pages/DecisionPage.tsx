import { useQuery } from '@tanstack/react-query'
import { ArrowRight, CircleCheck, CircleX, Clock, Columns3, Copy, KeyRound, Minus, Radar, TriangleAlert, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { PRIMARY, SECONDARY } from '../components/buttons'
import { TicketButton } from '../components/TicketButton'
import { KeyMetrics, LoadingState, NextBar, PageHeader, Panel, SectionTitle, StateMessage, Tag } from '../components/ui'
import { api } from '../lib/api'
import { useJourney, type Journey } from '../lib/journey'
import type { PeopleResult } from '../lib/types'

type Level = 'good' | 'check' | 'bad' | 'todo'
type Part = { step: string; to: string; level: Level; text: string }
const ICONS = {
  good: { icon: CircleCheck, className: 'bg-success-50 text-success-600', label: 'Good' },
  check: { icon: TriangleAlert, className: 'bg-warning-50 text-warning-600', label: 'Check' },
  bad: { icon: CircleX, className: 'bg-error-50 text-error-600', label: 'Problem' },
  todo: { icon: Minus, className: 'bg-neutral-50 text-muted', label: 'Not done' },
}

/** Key columns that aren't mapped, or that are empty for every person. */
function missingKeys(j: Journey): string[] {
  const empty = (label: string) => j.people?.fields.some((f) => f.label === label && !f.pct)
  return [...new Set([...(j.missing ?? []), ...(empty('Company') ? ['Current company'] : []), ...(empty('Location') ? ['Location'] : [])])]
}

/** Plain rules, so anyone can see why. */
function decide(j: Journey) {
  const h = j.harvest
  const missing = missingKeys(j)
  const parts: Part[] = [
    h
      ? { step: 'Can we collect it?', to: '/harvest', level: h.result === 'easy' && !h.needs_approval ? 'good' : h.result === 'blocked' || h.result === 'wrong_page' ? 'bad' : 'check', text: h.reason }
      : { step: 'Can we collect it?', to: '/harvest', level: 'todo', text: 'Not checked yet.' },
    j.columns
      ? { step: 'Does it fit our columns?', to: '/mapping', level: missing.length === 0 ? 'good' : missing.length > 2 ? 'bad' : 'check', text: missing.length ? `Its people have no ${missing.join(' or ').toLowerCase()}.` : 'All our key columns are there.' }
      : { step: 'Does it fit our columns?', to: '/mapping', level: 'todo', text: 'Not mapped yet.' },
  ]
  const [collect, fit] = parts.map((p) => p.level)
  const known = h?.already_collected
  const verdict = known
    ? { label: 'Already in Draup', className: 'border-line bg-neutral-50 text-neutral-700', text: 'This is not a new source. Use the profiles we have.' }
    : collect === 'bad'
      ? { label: 'Not now', className: 'border-warning-100 bg-warning-50 text-warning-600', text: h?.result === 'wrong_page' ? 'Find the page that lists people first.' : 'We are not allowed to collect it yet.' }
      : fit === 'todo' || collect === 'todo'
        ? { label: 'Not ready yet', className: 'border-line bg-neutral-50 text-neutral-700', text: 'Finish the steps marked as not done.' }
        : fit === 'bad'
          ? { label: 'Skip it', className: 'border-error-100 bg-error-50 text-error-600', text: 'It is missing too many of our key columns.' }
          : fit === 'good' && h?.needs_approval
            ? { label: 'Add it, once approved', className: 'border-success-100 bg-success-50 text-success-600', text: 'It is easy to collect and has our key columns. Someone must approve collecting it first.' }
            : fit === 'good' && collect === 'good'
              ? { label: 'Add it', className: 'border-success-100 bg-success-50 text-success-600', text: 'We can collect it, and it has our key columns.' }
              : { label: 'Maybe', className: 'border-warning-100 bg-warning-50 text-warning-600', text: 'It could work, but look at the points marked to check.' }
  const next = [
    ...(h?.needs_approval ? ['Get approval to collect it, because the site asks bots not to.'] : []),
    ...(h?.route && !known ? h.route.steps.filter((s) => !/column mapping/i.test(s)) : []),
    ...(missing.length ? [`Decide how to fill ${missing.join(' and ').toLowerCase()}, or accept the gap.`] : []),
    'Read the source’s terms of use.',
  ]
  return { parts, verdict, next, known }
}

/** 7200000 becomes "7.2 million". */
function big(n: number): string {
  return n >= 1_000_000 ? `${(n / 1_000_000).toLocaleString('en-US', { maximumFractionDigits: 1 })} million` : n.toLocaleString('en-US')
}

function peopleCount(p?: PeopleResult): string {
  if (!p?.people) return 'Not known'
  return `${p.about ? 'About ' : p.at_least ? 'At least ' : ''}${p.about ? big(p.people) : p.people.toLocaleString('en-US')}`
}

/** Labels with a bar for each share. */
function Bars({ rows }: { rows: { label: string; pct: number; value?: string }[] }) {
  return (
    <ul className="space-y-3">
      {rows.map((r) => (
        <li key={r.label}>
          <div className="mb-1 flex justify-between gap-3 text-general">
            <span className="min-w-0 break-words text-ink">{r.label}</span>
            <span className={`shrink-0 font-semibold ${r.pct ? 'text-ink' : 'text-muted'}`}>{r.value ?? (r.pct ? `${r.pct}%` : 'None')}</span>
          </div>
          <div aria-hidden className="h-2 overflow-hidden rounded-full bg-neutral-100">
            <div className="h-full rounded-full bg-action" style={{ width: `${r.pct}%` }} />
          </div>
        </li>
      ))}
    </ul>
  )
}

function ColumnList({ title, names }: { title: string; names: string[] }) {
  return (
    <div className="space-y-2">
      <p className="font-semibold text-ink">{title}</p>
      <div className="flex flex-wrap gap-2">{names.map((n) => <Tag key={n}>{n}</Tag>)}</div>
    </div>
  )
}

/** How many people, what they do, where they are and what we would know about them. */
function People({ people: p, who }: { people: PeopleResult; who?: string | null }) {
  const places = p.places.items.filter((x) => p.counted || x.pct >= 5)
  const partly = `From the first ${p.read.toLocaleString('en-US')} people we read.`
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Panel className="space-y-4 p-5">
        <h3 className="font-semibold text-ink">What kind of profiles</h3>
        {who && <p className="text-body">{who}</p>}
        {p.kinds.items.length > 0 && (p.counted
          ? <Bars rows={p.kinds.items.map((k) => ({ ...k, value: `${k.people.toLocaleString('en-US')} (${k.pct || '<1'}%)` }))} />
          : <div className="flex flex-wrap gap-2">{p.kinds.items.map((k) => <Tag key={k.label}>{k.label}</Tag>)}</div>)}
        {places.length > 0 && <p className="text-body"><span className="font-semibold text-ink">Most are in:</span> {places.map((x) => x.label).join(' · ')}</p>}
        <p className="text-small text-muted">
          {p.counted
            ? ['Counted over the whole source.', p.kinds.others > 0 && `${p.kinds.others.toLocaleString('en-US')} more kinds.`, ...p.left_out.map((l) => `Left out: ${l.count.toLocaleString('en-US')} ${l.label.toLowerCase()}.`)].filter(Boolean).join(' ')
            : `${partly} The whole source can have more kinds.`}
        </p>
      </Panel>
      <Panel className="space-y-4 p-5">
        <h3 className="font-semibold text-ink">What each profile will have</h3>
        <Bars rows={p.fields} />
        <p className="text-small text-muted">Share of people who have it. {p.whole ? 'Counted in the whole file.' : partly}</p>
      </Panel>
    </div>
  )
}

export default function DecisionPage() {
  const { journey, update } = useJourney()
  const facts = Object.fromEntries((journey?.harvest?.facts ?? []).map((f) => [f.label, f.value]))
  const found = useQuery({
    queryKey: ['people', journey?.url, journey?.example, journey?.columns],
    queryFn: () =>
      api.people({
        csv: journey!.sample!.csv, columns: journey!.columns!, url: journey!.url, example: journey!.example,
        total: journey!.sample!.total ?? (facts.Rows ? Number(facts.Rows.replace(/\D/g, '')) : null), total_estimated: journey!.sample!.total_estimated, stated: facts.People,
      }),
    enabled: !!journey?.sample && !!journey.columns && !journey.people,
    staleTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
  })
  useEffect(() => {
    if (found.data) update({ people: found.data })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [found.data])
  const [copied, setCopied] = useState('')
  if (!journey) {
    return (
      <div className="space-y-8">
        <PageHeader step={4} title="Should we add this source?">The verdict from the earlier steps, and what to do next.</PageHeader>
        <StateMessage>Start by finding a source or checking a link. <Link to="/" className="font-semibold text-action hover:underline">Find a source</Link></StateMessage>
      </div>
    )
  }
  const { parts, verdict, next, known } = decide(journey)
  const people = journey.people ?? found.data
  const who = journey.harvest?.who
  const all = journey.mapping?.columns.length
  const added = journey.approval?.columns.filter((c) => c.new_column).length ?? 0
  const missing = missingKeys(journey)
  const has = people?.fields.filter((f) => f.pct >= 50).map((f) => f.label.toLowerCase()) ?? []
  const summaryLine = people && [
    `${peopleCount(people)} people${who ? `: ${who.replace(/\.$/, '')}` : ''}.`,
    has.length ? `Most have a ${has.join(', ').replace(/, ([^,]*)$/, ' and $1')}.` : '',
  ].join(' ')
  const metrics = [
    { label: 'Profiles to add', value: found.isFetching ? 'Counting…' : peopleCount(people), icon: Users, tone: 'indigo' as const },
    { label: added ? `Columns mapped, plus ${added} new` : 'Columns mapped', value: journey.columns && all ? `${Object.keys(journey.columns).length} of ${all}` : 'Not mapped', icon: Columns3, tone: 'green' as const },
    { label: 'Key columns missing', value: journey.columns ? String(missing.length) : 'Not known', icon: KeyRound, tone: missing.length ? 'orange' as const : 'green' as const },
    { label: 'Effort to collect', value: facts.Effort ?? 'Not known', icon: Clock, tone: 'indigo' as const },
  ]
  const summary = [
    `${journey.name}: ${verdict.label}`, verdict.text, '',
    ...(people ? [`- Profiles to add: ${peopleCount(people)}. ${people.note}`] : []),
    ...(who ? [`- Who they are: ${who}`] : []),
    ...(people?.kinds.items.length ? [`- Kinds: ${people.kinds.items.map((k) => k.label).join(', ')}`] : []),
    ...parts.map((p) => `- ${p.step} ${p.text}`),
    ...(journey.url ? ['', `Source: ${journey.url}`] : []), '', 'Next steps', ...next.map((s, i) => `${i + 1}. ${s}`),
  ].join('\n')

  return (
    <div className="space-y-8">
      <PageHeader step={4} title="Should we add this source?">The verdict from the earlier steps, and what to do next.</PageHeader>
      <Panel className="animate-rise space-y-2.5 p-5 sm:p-6">
        <div className="text-small font-medium text-muted">Verdict for {journey.name}</div>
        <span className={`inline-flex items-center rounded-md border px-3 py-1 text-h2 font-semibold ${verdict.className}`}>{verdict.label}</span>
        <p className="max-w-2xl text-body">{verdict.text}</p>
        {people?.people && <p className="max-w-2xl text-body">{summaryLine}</p>}
      </Panel>
      <KeyMetrics title="At a glance" metrics={metrics} />
      {found.isFetching && <LoadingState title="Counting the people in this source" detail="We count the whole source when we can." expected="a few seconds, up to 90 for a big file" slowAfter={120} />}
      {found.error && <StateMessage>We could not count its people. {found.error.message}</StateMessage>}
      {people && (
        <section>
          <SectionTitle>Who we would add</SectionTitle>
          <People people={people} who={who} />
          <p className="mt-3 text-small text-muted">{people.note} Some of these people may already be in Draup.</p>
        </section>
      )}
      {journey.columns && (
        <section>
          <SectionTitle>Columns we would load</SectionTitle>
          <Panel className="space-y-4 p-5">
            <ColumnList title={`${Object.keys(journey.columns).length} go to columns we have`} names={Object.keys(journey.columns)} />
            {added > 0 && <ColumnList title={`${added} need a new column`} names={journey.approval!.columns.filter((c) => c.new_column).map((c) => c.source_column)} />}
            {!!all && all > Object.keys(journey.columns).length + added && <p className="text-small text-muted">{all - Object.keys(journey.columns).length - added} more are not loaded, because nobody mapped them.</p>}
          </Panel>
        </section>
      )}
      <section>
        <SectionTitle>Why</SectionTitle>
        <div className="grid gap-3 md:grid-cols-2">
          {parts.map((p) => {
            const { icon: Icon, className, label } = ICONS[p.level]
            return (
              <Panel key={p.step} className="flex flex-col gap-2 p-4">
                <div className="flex items-center gap-3">
                  <span className={`flex size-7 shrink-0 items-center justify-center rounded-md ${className}`}><Icon size={15} role="img" aria-label={label} /></span>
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
                  <span className="flex size-6 shrink-0 items-center justify-center rounded-full border border-neutral-300 text-small font-semibold text-muted tabular-nums">{i + 1}</span>
                  <span className="pt-0.5">{s}</span>
                </li>
              ))}
            </ol>
          </Panel>
        </section>
      )}
      <NextBar>
        <p className="flex flex-1 basis-60 items-center gap-2 text-body">
          {parts.some((p) => p.level === 'todo')
            ? 'Copy the summary to share where this source stands, or finish the open steps first.'
            : journey.ticket?.key ? 'The ticket is created. Copy the summary to share the verdict.' : 'Create the ticket for the engineers, or copy the summary to share the verdict.'}
        </p>
        <span className="text-muted" role="status">{copied}</span>
        <button
          type="button"
          className={SECONDARY}
          onClick={() => navigator.clipboard.writeText(summary).then(() => setCopied('Copied'), () => setCopied('Could not copy.'))}
        >
          <Copy size={14} aria-hidden /> Copy summary
        </button>
        <Link to="/" className={journey.approval && !known ? SECONDARY : PRIMARY}><Radar size={16} aria-hidden /> Find another source</Link>
        {!known && <TicketButton />}
      </NextBar>
    </div>
  )
}
