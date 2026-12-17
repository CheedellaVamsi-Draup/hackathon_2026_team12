import { useQuery } from '@tanstack/react-query'
import {
  ArrowRight, Building2, Check, ChevronDown, Database, ExternalLink, GraduationCap, IdCard, Layers,
  MapPinned, Radar, Search, Star, TrendingUp, Wallet, type LucideIcon,
} from 'lucide-react'
import { createElement, useMemo, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { useJourney } from '../lib/journey'
import type { CatalogueSource } from '../lib/types'
import { chip, INPUT, PRIMARY, SECONDARY } from './buttons'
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

const TONE_ORDER: CatalogueSource['tone'][] = ['green', 'amber', 'untested', 'red']
// We look for people, so this group opens first.
const PEOPLE = 'Professional profiles'
const PRIORITY_ORDER = ['Add first', 'Proposed', 'Not recommended']
const rank = (list: string[], value: string) => (list.includes(value) ? list.indexOf(value) : list.length)

/** The team's researched sources, grouped by section. Choosing one starts the journey with it. */
export default function SourceCatalogue({ picked, onPick }: { picked: string; onPick: (id: string) => void }) {
  const catalogue = useQuery({ queryKey: ['catalogue'], queryFn: api.catalogue, staleTime: Infinity })
  const [section, setSection] = useState(PEOPLE)
  const [query, setQuery] = useState('')
  const [priority, setPriority] = useState('')

  const all = useMemo(() => catalogue.data ?? [], [catalogue.data])
  const sections = useMemo(() => [...new Set(all.map((s) => s.section))].sort((a, b) => Number(b === PEOPLE) - Number(a === PEOPLE)), [all])
  // Search and the two filters apply first; the section list then counts what is left.
  const matching = useMemo(() => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean)
    return all
      .filter((s) => (!priority || s.priority === priority))
      .filter((s) => {
        const text = `${s.id} ${s.name} ${s.where} ${s.gives} ${s.why_add_it} ${s.platform_benefit}`.toLowerCase()
        return words.every((w) => text.includes(w))
      })
      .sort((a, b) => (a.top ?? 99) - (b.top ?? 99) || rank(PRIORITY_ORDER, a.priority) - rank(PRIORITY_ORDER, b.priority) || TONE_ORDER.indexOf(a.tone) - TONE_ORDER.indexOf(b.tone))
  }, [all, query, priority])
  const shown = section ? matching.filter((s) => s.section === section) : matching
  const chosen = all.find((s) => s.id === picked)
  const count = (value: string) => all.filter((s) => s.priority === value && (!section || s.section === section)).length

  if (catalogue.isPending) return <LoadingState title="Loading the source catalogue" />
  if (catalogue.error) return <StateMessage tone="error">Could not load the catalogue: {catalogue.error.message}</StateMessage>

  return (
    <div className="space-y-6">
      <Panel className="relative overflow-hidden p-5 sm:p-6">
        <div className="relative space-y-4">
          <div>
            <SectionTitle>Source catalogue</SectionTitle>
            <p className="-mt-1 text-body text-muted">
              {all.length} sources the team has researched. Choose one to check whether we can collect it.
            </p>
          </div>
          <label className="block text-small font-semibold text-ink">
            <span className="inline-flex items-center gap-1.5"><Search size={14} className="text-action" aria-hidden /> Search the catalogue</span>
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Nurses, lawyers, France, Texas…" className={INPUT} />
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <span className="mr-1 w-24 text-small font-semibold text-muted">Priority</span>
            <button type="button" className={chip(priority === '')} aria-pressed={priority === ''} onClick={() => setPriority('')}>All</button>
            {PRIORITY_ORDER.map((p) => (
              <button key={p} type="button" className={chip(priority === p)} aria-pressed={priority === p} onClick={() => setPriority(priority === p ? '' : p)}>
                {p === 'Add first' && <Star size={12} aria-hidden />} {p} <span className="text-muted">{count(p)}</span>
              </button>
            ))}
          </div>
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
                  <h3 className="flex items-center gap-2.5 text-h3 font-semibold text-ink-strong">
                    <span className="text-neutral-400"><SectionIcon section={s} /></span>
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
      className={`flex shrink-0 items-center gap-2.5 whitespace-nowrap rounded-md border px-3 py-1.5 text-left text-small font-medium transition-colors lg:whitespace-normal lg:border-transparent lg:px-2.5 lg:py-2 lg:text-general ${
        active ? 'border-neutral-300 bg-surface text-heading lg:bg-neutral-200/60' : 'border-line bg-surface text-body hover:text-heading lg:bg-transparent lg:hover:bg-neutral-100'
      } ${count === 0 && !active ? 'opacity-50' : ''}`}
    >
      <Icon size={16} className="shrink-0" aria-hidden />
      <span className="min-w-0 flex-1">{label}</span>
      <span className="text-small text-muted tabular-nums">{count}</span>
    </button>
  )
}

function SourceRow({ source, picked, onPick }: { source: CatalogueSource; picked: boolean; onPick: () => void }) {
  return (
    <li>
      <Panel className={`p-4 transition-colors sm:p-5 ${picked ? 'border-primary-400 bg-primary-50/40' : 'hover:border-neutral-300'}`}>
        <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
          <span className="flex h-7 min-w-10 shrink-0 items-center justify-center rounded-sm bg-neutral-100 px-1.5 text-small font-medium text-muted">{source.id}</span>
          <div className="min-w-56 flex-1 space-y-2">
            <h4 className="text-h4 font-semibold text-ink-strong">{source.name}</h4>
            <div className="flex flex-wrap gap-1.5">
              {source.priority === 'Add first' ? (
                <span className="inline-flex min-h-6 items-center gap-1 rounded-sm border border-primary-200 bg-primary-50 px-1.5 text-small font-semibold text-action"><Star size={12} aria-hidden /> Add first</span>
              ) : (
                <Tag>{source.priority}</Tag>
              )}
              {source.access && <Tag>Access: {source.access}</Tag>}
              <Tag>{source.primacy}</Tag>
            </div>
            <p className="text-body">{source.gives}</p>
            {source.note && <p className="rounded-md bg-neutral-50 px-3 py-2 text-small text-body"><b className="font-semibold text-ink">What we know:</b> {source.note}</p>}
          </div>
          <button
            type="button"
            aria-pressed={picked}
            onClick={onPick}
            className={picked ? PRIMARY : SECONDARY}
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
      <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-neutral-100 text-neutral-600"><SectionIcon section={source.section} /></span>
      <div className="min-w-48 flex-1">
        <p className="text-small text-muted">Chosen from {source.section}</p>
        <p className="truncate font-semibold text-ink-strong">{source.id} · {source.name}</p>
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
