import { useQuery } from '@tanstack/react-query'
import {
  ArrowRight, Ban, Building2, Check, CircleAlert, CircleCheck, CircleHelp, ChevronDown, Database, ExternalLink, GraduationCap, IdCard, Layers,
  MapPinned, Radar, Search, Star, TrendingUp, Wallet, type LucideIcon,
} from 'lucide-react'
import { createElement, useMemo, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { useJourney } from '../lib/journey'
import type { CatalogueSource } from '../lib/types'
import { chip, INPUT, PRIMARY } from './buttons'
import { LoadingState, NextBar, Panel, SectionTitle, StateMessage, Tag } from './ui'

const ICONS: Record<string, LucideIcon> = {
  'Company workforce': Building2,
  'Talent demand and pay': TrendingUp,
  'Professional profiles': IdCard,
  'Supply calibration and pipeline': GraduationCap,
  Compensation: Wallet,
  'Location and environment': MapPinned,
  Signals: Radar,
}
const iconFor = (section: string) => ICONS[section] ?? Database

function SectionIcon({ section, size = 16 }: { section: string; size?: number }) {
  return createElement(iconFor(section), { size, className: 'shrink-0', 'aria-hidden': true })
}

/**
 * The harvest check in plain words. The research sheet says Green, Amber or Red; people see what it means:
 * whether we tried to collect the data, and what happened.
 */
const TONES: Record<CatalogueSource['tone'], {
  label: string
  meaning: string
  reason: string
  icon: LucideIcon
  className: string
  soft: string
  text: string
}> = {
  green: {
    label: 'Ready to collect',
    meaning: 'We tried it: the data downloads freely, as files or an API with no key.',
    reason: 'What we found:',
    icon: CircleCheck,
    className: 'border-success-100 bg-success-50 text-success-600',
    soft: 'bg-success-50/70',
    text: 'text-success-600',
  },
  amber: {
    label: 'Possible, with effort',
    meaning: 'We reached the data, but it needs a free key or sign-up, a check of the terms, or extra work to pull out.',
    reason: "What's in the way:",
    icon: CircleAlert,
    className: 'border-warning-100 bg-warning-50 text-warning-600',
    soft: 'bg-warning-50/70',
    text: 'text-warning-600',
  },
  red: {
    label: 'Blocked for now',
    meaning: 'We tried and were refused: the terms forbid automated collection, or the site turns us away.',
    reason: "Why it's blocked:",
    icon: Ban,
    className: 'border-error-100 bg-error-50 text-error-600',
    soft: 'bg-error-50/70',
    text: 'text-error-600',
  },
  untested: {
    label: 'Not tried yet',
    meaning: 'Researched on paper only. Nobody has tried to collect it, so check it in the next step.',
    reason: 'What we know:',
    icon: CircleHelp,
    className: 'border-line bg-neutral-50 text-neutral-600',
    soft: 'bg-neutral-50',
    text: 'text-neutral-500',
  },
}

function ToneIcon({ tone, size = 14 }: { tone: CatalogueSource['tone']; size?: number }) {
  return createElement(TONES[tone].icon, { size, className: 'shrink-0', 'aria-hidden': true })
}

/** The plain label, plus what the sheet adds after the colour ("Green, except Japan" → "Ready to collect (except Japan)"). */
function verdictLabel(source: CatalogueSource): string {
  const label = TONES[source.tone].label
  if (source.tone === 'untested') return /not testable/i.test(source.verdict) ? "Couldn't be tried yet" : label
  const rest = source.verdict.replace(/^(green|amber|red)\b[,\s]*/i, '').replace(/^for\s+/i, '').trim()
  return rest ? `${label} (${rest})` : label
}
const TONE_ORDER: CatalogueSource['tone'][] = ['green', 'amber', 'red', 'untested']
const PRIORITY_ORDER = ['Add first', 'Proposed', 'Not recommended']
const rank = (list: string[], value: string) => (list.includes(value) ? list.indexOf(value) : list.length)

/** The team's researched sources, grouped by section. Choosing one starts the journey with it. */
export default function SourceCatalogue({ picked, onPick }: { picked: string; onPick: (id: string) => void }) {
  const catalogue = useQuery({ queryKey: ['catalogue'], queryFn: api.catalogue, staleTime: Infinity })
  const [section, setSection] = useState('')
  const [query, setQuery] = useState('')
  const [priority, setPriority] = useState('')
  const [tone, setTone] = useState('')

  const all = useMemo(() => catalogue.data ?? [], [catalogue.data])
  const sections = useMemo(() => [...new Set(all.map((s) => s.section))], [all])
  // Search and the two filters apply first; the section list then counts what is left.
  const matching = useMemo(() => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean)
    return all
      .filter((s) => (!priority || s.priority === priority) && (!tone || s.tone === tone))
      .filter((s) => {
        const text = `${s.id} ${s.name} ${s.where} ${s.gives} ${s.why_add_it} ${s.platform_benefit}`.toLowerCase()
        return words.every((w) => text.includes(w))
      })
      .sort((a, b) => rank(PRIORITY_ORDER, a.priority) - rank(PRIORITY_ORDER, b.priority) || TONE_ORDER.indexOf(a.tone) - TONE_ORDER.indexOf(b.tone))
  }, [all, query, priority, tone])
  const shown = section ? matching.filter((s) => s.section === section) : matching
  const chosen = all.find((s) => s.id === picked)
  const count = (key: 'priority' | 'tone', value: string) => all.filter((s) => s[key] === value).length

  if (catalogue.isPending) return <LoadingState title="Loading the source catalogue" />
  if (catalogue.error) return <StateMessage tone="error">Could not load the catalogue: {catalogue.error.message}</StateMessage>

  return (
    <div className="space-y-6">
      <Panel className="relative overflow-hidden p-5 sm:p-6">
        <div aria-hidden className="pointer-events-none absolute -top-24 -right-16 size-64 rounded-full bg-linear-to-br from-primary-100 to-secondary-100 opacity-60 blur-3xl" />
        <div className="relative space-y-4">
          <div>
            <SectionTitle>Source catalogue</SectionTitle>
            <p className="-mt-1 text-body text-muted">
              {all.length} sources the team has already researched, in {sections.length} groups. Pick a group, then choose the dataset to check.
            </p>
          </div>
          <label className="block text-small font-semibold text-ink">
            <span className="inline-flex items-center gap-1.5"><Search size={14} className="text-action" aria-hidden /> Search the catalogue</span>
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Headcount, Japan, nurses, pay…" className={INPUT} />
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <span className="mr-1 w-24 text-small font-semibold text-muted">Priority</span>
            <button type="button" className={chip(priority === '')} aria-pressed={priority === ''} onClick={() => setPriority('')}>All</button>
            {PRIORITY_ORDER.map((p) => (
              <button key={p} type="button" className={chip(priority === p)} aria-pressed={priority === p} onClick={() => setPriority(priority === p ? '' : p)}>
                {p === 'Add first' && <Star size={12} aria-hidden />} {p} <span className="text-muted">{count('priority', p)}</span>
              </button>
            ))}
          </div>
          <fieldset className="space-y-2">
            <legend className="flex w-full flex-wrap items-baseline justify-between gap-x-3">
              <span className="text-small font-semibold text-muted">Can we collect it? <span className="font-normal">The team tried each source; pick one to filter.</span></span>
              {tone && <button type="button" className="text-small font-semibold text-action hover:underline" onClick={() => setTone('')}>Show all</button>}
            </legend>
            <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
              {TONE_ORDER.map((t) => {
                const active = tone === t
                return (
                  <button
                    key={t}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setTone(active ? '' : t)}
                    className={`rounded-md border p-3 text-left transition ${
                      active ? `${TONES[t].className} shadow-low ring-2 ring-current/20` : tone ? 'border-line bg-surface opacity-60 hover:opacity-100' : 'border-line bg-surface hover:border-primary-200 hover:shadow-low'
                    }`}
                  >
                    <span className={`flex items-center gap-1.5 font-semibold ${TONES[t].text}`}>
                      <ToneIcon tone={t} size={16} /> {TONES[t].label}
                      <span className="ml-auto rounded-full bg-surface px-2 text-tiny font-semibold text-muted">{count('tone', t)}</span>
                    </span>
                    <span className="mt-1 block text-small text-body">{TONES[t].meaning}</span>
                  </button>
                )
              })}
            </div>
          </fieldset>
        </div>
      </Panel>

      <div className="grid gap-6 lg:grid-cols-[15rem_minmax(0,1fr)]">
        <nav aria-label="Source groups" className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1 lg:sticky lg:top-6 lg:mx-0 lg:flex-col lg:self-start lg:overflow-visible lg:px-0">
          <GroupButton icon={Layers} label="All groups" count={matching.length} active={section === ''} onClick={() => setSection('')} />
          {sections.map((s) => (
            <GroupButton key={s} icon={iconFor(s)} label={s} count={matching.filter((m) => m.section === s).length} active={section === s} onClick={() => setSection(s)} />
          ))}
        </nav>

        <div aria-live="polite" className="min-w-0 space-y-8">
          {shown.length === 0 ? (
            <StateMessage>No source matches. Clear the search or a filter.</StateMessage>
          ) : (
            sections.filter((s) => !section || s === section).map((s) => {
              const items = shown.filter((m) => m.section === s)
              if (!items.length) return null
              return (
                <section key={s} className="animate-rise space-y-3">
                  <h3 className="flex items-center gap-2.5 text-h3 font-bold text-ink-strong">
                    <span className="flex size-8 items-center justify-center rounded-full bg-linear-to-br from-primary-50 to-secondary-100 text-action"><SectionIcon section={s} /></span>
                    {s} <span className="text-general font-medium text-muted">{items.length}</span>
                  </h3>
                  <ul className="space-y-3">
                    {items.map((item) => <SourceRow key={item.id} source={item} picked={item.id === picked} onPick={() => onPick(item.id === picked ? '' : item.id)} />)}
                  </ul>
                </section>
              )
            })
          )}
        </div>
      </div>

      {chosen && <ChosenBar source={chosen} />}
    </div>
  )
}

function GroupButton({ icon: Icon, label, count, active, onClick }: { icon: LucideIcon; label: string; count: number; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={`flex shrink-0 items-center gap-2.5 whitespace-nowrap rounded-full border lg:whitespace-normal px-3 py-1.5 text-left text-small font-medium transition lg:rounded-md lg:px-3 lg:py-2.5 lg:text-general ${
        active ? 'border-primary-300 bg-primary-50 text-action shadow-low' : 'border-line bg-surface text-body hover:border-primary-200 hover:bg-primary-50 hover:text-action'
      } ${count === 0 && !active ? 'opacity-50' : ''}`}
    >
      <Icon size={16} className="shrink-0" aria-hidden />
      <span className="min-w-0 flex-1">{label}</span>
      <span className={`rounded-full px-2 text-tiny font-semibold ${active ? 'bg-surface text-action' : 'bg-neutral-50 text-muted'}`}>{count}</span>
    </button>
  )
}

function SourceRow({ source, picked, onPick }: { source: CatalogueSource; picked: boolean; onPick: () => void }) {
  const tone = TONES[source.tone]
  return (
    <li>
      <Panel className={`p-4 transition sm:p-5 ${picked ? 'border-primary-300 ring-4 ring-primary-100' : 'hover:border-primary-200 hover:shadow-mid'}`}>
        <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
          <span className="flex h-7 min-w-10 shrink-0 items-center justify-center rounded-full bg-primary-50 px-2 text-small font-bold text-action">{source.id}</span>
          <div className="min-w-56 flex-1 space-y-2">
            <h4 className="text-h4 font-bold text-ink-strong">{source.name}</h4>
            <div className="flex flex-wrap gap-1.5">
              {source.priority === 'Add first' ? (
                <span className="inline-flex min-h-6 items-center gap-1 rounded-full border border-primary-200 bg-primary-50 px-2.5 text-small font-semibold text-action"><Star size={12} aria-hidden /> Add first</span>
              ) : (
                <Tag>{source.priority}</Tag>
              )}
              <span title={tone.meaning} className={`inline-flex min-h-6 items-center gap-1.5 rounded-full border px-2.5 text-small font-semibold ${tone.className}`}>
                <ToneIcon tone={source.tone} size={13} /> {verdictLabel(source)}
              </span>
              {source.access && <Tag>Access: {source.access}</Tag>}
              <Tag>{source.primacy}</Tag>
            </div>
            <p className="text-body">{source.gives}</p>
            {source.note && (
              <p className={`flex gap-2 rounded-md px-3 py-2 text-small text-body ${tone.soft}`}>
                <span className={`mt-0.5 ${tone.text}`}><ToneIcon tone={source.tone} size={14} /></span>
                <span><b className="font-semibold text-ink">{tone.reason}</b> {source.note}</span>
              </p>
            )}
          </div>
          <button
            type="button"
            aria-pressed={picked}
            onClick={onPick}
            className={picked ? `${PRIMARY} px-4 py-2` : 'inline-flex items-center gap-1.5 rounded-full border border-primary-200 bg-surface px-4 py-2 text-general font-semibold text-action transition hover:bg-primary-50'}
          >
            {picked ? <><Check size={16} strokeWidth={3} aria-hidden /> Chosen</> : 'Choose'}
          </button>
        </div>
        <details className="group mt-3 border-t border-divider pt-3">
          <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-small font-semibold text-action [&::-webkit-details-marker]:hidden">
            <ChevronDown size={14} className="transition group-open:rotate-180" aria-hidden /> Why it matters and how to get it
          </summary>
          <dl className="mt-3 grid gap-x-4 gap-y-2 text-body sm:grid-cols-[9rem_minmax(0,1fr)]">
            <Item label="Why add it">{source.why_add_it}</Item>
            <Item label="For the platform">{source.platform_benefit}</Item>
            <Item label="Who enters it">{source.who_enters_it}</Item>
            <Item label="Where">
              {source.links.length ? (
                <span className="flex flex-wrap gap-x-3 gap-y-1">
                  {source.links.map((l) => (
                    <a key={l} href={l} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 break-all text-action hover:underline">
                      <ExternalLink size={12} className="shrink-0" aria-hidden /> {l.replace(/^https:\/\//, '')}
                    </a>
                  ))}
                </span>
              ) : source.where}
            </Item>
          </dl>
        </details>
      </Panel>
    </li>
  )
}

function Item({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-small font-semibold text-muted uppercase sm:pt-0.5">{label}</dt>
      <dd className="min-w-0">{children}</dd>
    </>
  )
}

/** Stays at the bottom of the screen once a source is chosen, with the button to check it. */
function ChosenBar({ source }: { source: CatalogueSource }) {
  const { start } = useJourney()
  const navigate = useNavigate()
  return (
    <NextBar className="sticky bottom-4 z-10 animate-rise">
      <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-linear-to-br from-primary-500 to-secondary-500 text-surface"><SectionIcon section={source.section} /></span>
      <div className="min-w-48 flex-1">
        <p className="text-small text-muted">Chosen from {source.section}</p>
        <p className="truncate font-semibold text-ink-strong">{source.id} · {source.name}</p>
        <p className={`flex items-center gap-1.5 text-small font-medium ${TONES[source.tone].text}`}><ToneIcon tone={source.tone} size={13} /> {verdictLabel(source)}</p>
        {!source.url && <p className="text-small text-warning-600">It names no single site, so add its link on the next step.</p>}
      </div>
      <button
        type="button"
        className={`${PRIMARY} w-full sm:w-auto`}
        onClick={() => {
          start({ name: source.name, url: source.url || undefined })
          navigate(source.url ? `/harvest?url=${encodeURIComponent(source.url)}` : '/harvest')
        }}
      >
        Check this source <ArrowRight size={16} aria-hidden />
      </button>
    </NextBar>
  )
}
