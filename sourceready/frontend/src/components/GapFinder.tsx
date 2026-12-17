import { useQuery } from '@tanstack/react-query'
import { ArrowRight, ChevronDown, CircleAlert, Database, ExternalLink, Globe, Search, TriangleAlert, UserX, Users } from 'lucide-react'
import { useState } from 'react'
import { api } from '../lib/api'
import type { GapAnalysis, KnownSource } from '../lib/types'
import { INPUT, PRIMARY, SMALL } from './buttons'
import { KeyMetrics, LoadingState, Panel, SectionTitle, StateMessage, Tag } from './ui'

// The first two tabs of Find a source: Country (Trino measures where our profiles are thin) and Job
// family (pick one of the families that measurement gave; it becomes the search on the Source tab).
// Used only on the Find a source page.

const PILL = 'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-small font-semibold whitespace-nowrap'
const KIND = {
  lead: 'border-warning-100 bg-warning-50 text-warning-600',
  loaded: 'border-success-100 bg-success-50 text-success-600',
  commercial: 'border-line bg-neutral-50 text-neutral-600',
  not_people: 'border-line bg-neutral-50 text-neutral-600',
  dead: 'border-error-100 bg-error-50 text-error-600',
}

const fmt = (n: number) => {
  if (n >= 999_500) {
    const m = n / 1e6
    return `${(m >= 10 ? m.toFixed(1) : m.toFixed(2)).replace(/\.?0+$/, '')}M`
  }
  return n >= 1000 ? `${Math.round(n / 1000)}K` : String(Math.round(n))
}
const cov = (c: number | null) => (c == null ? 'n/a' : c >= 100 ? '100%+' : c > 0 && c < 0.1 ? '<0.1%' : `${c < 10 ? c.toFixed(1) : Math.round(c)}%`)

// One measurement per country and job scope, shared by both tabs and kept, so switching tabs never asks Trino again.
const analysisQuery = (country: string, frontline: boolean) => ({
  queryKey: ['gap-analysis', country, frontline],
  queryFn: () => api.gapAnalyse(country, frontline),
  enabled: country !== '',
  staleTime: Infinity,
  gcTime: Infinity,
  retry: false,
  refetchOnWindowFocus: false,
})

/** Tab 1: choose a country, measure its gaps, and see its families ranked by people missing. */
export function CountryStep({ country, frontline, onFrontline, onMeasure, onNext }: {
  country: string
  frontline: boolean
  onFrontline: (frontline: boolean) => void
  onMeasure: (country: string) => void
  onNext: () => void
}) {
  const list = useQuery({ queryKey: ['gap-countries', frontline], queryFn: () => api.gapCountries(frontline), staleTime: Infinity })
  const analysis = useQuery(analysisQuery(country, frontline))

  return (
    <Panel className="space-y-5 p-5 sm:p-6">
      <div>
        <SectionTitle>Where is our people data thin?</SectionTitle>
        <p className="-mt-1 text-body text-muted">Choose a country. We ask Draup's data how many of its workers we have profiles for, family by family.</p>
      </div>
      <CountryForm key={country} country={country} names={list.data?.countries.map((c) => c.country) ?? []} busy={analysis.isFetching} onPick={onMeasure} />
      <label className="inline-flex items-center gap-2 text-small font-semibold text-ink">
        <input type="checkbox" checked={frontline} onChange={(e) => onFrontline(e.target.checked)} className="size-4 accent-primary-500" />
        Frontline jobs only
      </label>

      {country && analysis.isFetching ? (
        <LoadingState title={`Measuring the gaps in ${country}`} detail="Asking Draup's Trino for the workforce and our profiles, family by family" expected="1 to 3 minutes" slowAfter={150} />
      ) : country && analysis.error ? (
        <StateMessage tone="error">{analysis.error.message}</StateMessage>
      ) : analysis.data ? (
        <Measurement data={analysis.data} onNext={onNext} />
      ) : list.error ? (
        <StateMessage tone="error">Could not load the countries: {list.error.message}</StateMessage>
      ) : null}
    </Panel>
  )
}

/** Tab 2: choose one of the families the country's measurement gave, to search for its sources. */
export function FamilyStep({ country, family, frontline, onFamily, onSearch, onBack }: {
  country: string
  family: string
  frontline: boolean
  onFamily: (family: string) => void
  onSearch: (need: string, place: string) => void
  onBack: () => void
}) {
  const analysis = useQuery(analysisQuery(country, frontline))
  const data = analysis.data
  // Only a family this measurement gave can be chosen; one from the address bar that it didn't give is ignored.
  const picked = data?.families.some((f) => f.name === family) ? family : ''
  const back = <button type="button" className="font-semibold text-action hover:underline" onClick={onBack}>Go to Country</button>
  return (
    <Panel className="space-y-5 p-5 sm:p-6">
      <div>
        <SectionTitle>Which job family?</SectionTitle>
        <p className="-mt-1 text-body text-muted">Choose from the families measured for {country || 'the country'}, largest gap first.</p>
      </div>
      {country === '' ? (
        <StateMessage>Choose a country first. {back}</StateMessage>
      ) : analysis.isFetching ? (
        <LoadingState title={`Measuring the gaps in ${country}`} detail="Asking Draup's Trino for the workforce and our profiles, family by family" expected="1 to 3 minutes" slowAfter={150} />
      ) : analysis.error ? (
        <StateMessage tone="error">{analysis.error.message} {back}</StateMessage>
      ) : data && data.families.length === 0 ? (
        <StateMessage>No family was measured for {data.country}. {back}</StateMessage>
      ) : data ? (
        <>
          <label className="block max-w-xl text-small font-semibold text-ink">
            Job family
            <select value={picked} onChange={(e) => onFamily(e.target.value)} className={`${INPUT} cursor-pointer`}>
              <option value="">Choose one of the {data.families.length} families measured for {data.country}</option>
              {data.families.map((f, k) => (
                <option key={f.name} value={f.name}>{data.source !== 'saved' ? `${k + 1}. ${f.name} · ${fmt(f.missing)} missing` : f.name}</option>
              ))}
            </select>
          </label>
          {picked ? (
            <FamilyPanel key={`${data.country}|${picked}|${data.as_of}`} country={data.country} family={picked} onSearch={onSearch} />
          ) : (
            <p className="text-small text-muted">The full ranking is on the Country tab.</p>
          )}
        </>
      ) : null}
    </Panel>
  )
}

function CountryForm({ country, names, busy, onPick }: { country: string; names: string[]; busy: boolean; onPick: (c: string) => void }) {
  const [chosen, setChosen] = useState(country)
  const sorted = [...names].sort((a, b) => a.localeCompare(b))
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault()
        if (chosen) onPick(chosen)
      }}
    >
      <label className="min-w-60 flex-1 text-small font-semibold text-ink">
        <span className="inline-flex items-center gap-1.5"><Globe size={14} className="text-action" aria-hidden /> Country</span>
        <select value={chosen} disabled={!sorted.length} onChange={(e) => setChosen(e.target.value)} className={`${INPUT} cursor-pointer`}>
          <option value="">{sorted.length ? `Choose one of ${sorted.length} countries` : 'Loading the countries…'}</option>
          {sorted.map((n) => <option key={n} value={n}>{n}</option>)}
        </select>
      </label>
      <button type="submit" className={`${PRIMARY} h-[2.875rem]`} disabled={busy || !chosen}>
        <Database size={16} aria-hidden /> {busy ? 'Measuring…' : 'Measure the gaps'}
      </button>
    </form>
  )
}

/** The country's measurement: where the numbers came from, the totals, and every family ranked by people missing. */
function Measurement({ data, onNext }: { data: GapAnalysis; onNext: () => void }) {
  const [all, setAll] = useState(false)
  const shown = all ? data.families : data.families.slice(0, 15)
  const t = data.totals
  // Real numbers come live from Trino or from the country's stored file (gap_data/). With neither,
  // every number is 0 and the families are in name order, not ranked.
  const live = data.source !== 'saved'
  return (
    <div className="space-y-5">
      {data.source === 'trino' ? (
        <p className={`${PILL} border-success-100 bg-success-50 text-success-600`}><Database size={12} aria-hidden /> Live from Trino · {data.as_of}</p>
      ) : data.source === 'stored' ? (
        <p className={`${PILL} border-success-100 bg-success-50 text-success-600`}><Database size={12} aria-hidden /> {data.note}</p>
      ) : (
        <p className="flex gap-2 rounded-md border border-warning-100 bg-warning-50 px-3 py-2 text-body">
          <TriangleAlert size={16} className="mt-1 shrink-0 text-warning-600" aria-hidden /> {data.note}
        </p>
      )}

      <KeyMetrics
        title={`${data.country}${data.frontline ? ', frontline jobs' : ''}`}
        metrics={[
          { label: 'Estimated workforce', value: fmt(t.workforce), icon: Users, tone: 'indigo' },
          { label: 'Our profiles', value: fmt(t.profiles), icon: Database, tone: 'green' },
          { label: 'Coverage', value: live ? cov(t.coverage_pct) : '0%', icon: Search, tone: 'yellow' },
          { label: 'People missing', value: fmt(t.missing), icon: UserX, tone: 'red' },
        ]}
      />

      <section>
        <div className="mb-2 flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-general font-semibold text-ink">
            {data.families.length} families{live ? ' ranked by people missing' : <span className="font-normal text-muted"> · in name order, the numbers need Trino</span>}
          </h3>
          {data.families.length > 0 && (
            <button type="button" className={PRIMARY} onClick={onNext}>Choose a job family <ArrowRight size={16} aria-hidden /></button>
          )}
        </div>
        {data.families.length === 0 ? (
          <StateMessage>No job family here has a workforce estimate{data.frontline ? ' among frontline jobs. Untick "Frontline jobs only".' : '.'}</StateMessage>
        ) : (
          <Panel className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left">
              <thead className="bg-table-head">
                <tr>
                  {['Family', 'Workforce', 'Profiles', 'Coverage', 'Missing'].map((h, k) => (
                    <th key={h} className={`h-11 px-4 text-small font-semibold tracking-wide whitespace-nowrap text-muted uppercase ${k ? 'text-right' : ''}`}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {shown.map((f, k) => (
                  <tr key={f.name} className="border-t border-divider">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-ink">{live && <span className="mr-1.5 text-small text-muted tabular-nums">{k + 1}.</span>}{f.name}</div>
                      <div className="text-small text-muted">{f.occupation}</div>
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">{fmt(f.workforce)}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{fmt(f.profiles)}</td>
                    <td className="px-4 py-3 text-right tabular-nums">
                      {live ? cov(f.coverage_pct) : '0%'}
                      {f.over_estimate && <span className="ml-1.5" title="More profiles than the estimate: the estimate may be low or profiles over-tagged"><Tag>check</Tag></span>}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold tabular-nums text-ink">{fmt(f.missing)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
        )}
        {data.families.length > 15 && (
          <button type="button" className={`${SMALL} mt-3`} onClick={() => setAll((a) => !a)}>
            <ChevronDown size={12} className={all ? 'rotate-180' : ''} aria-hidden /> {all ? 'Show the top 15' : `Show all ${data.families.length} families`}
          </button>
        )}
        {data.hidden.length > 0 && (
          <p className="mt-2 text-small text-muted">Not ranked, the estimate looks implausible: {data.hidden.join(', ')}.</p>
        )}
      </section>
    </div>
  )
}

function FamilyPanel({ country, family, onSearch }: { country: string; family: string; onSearch: (need: string, place: string) => void }) {
  const detail = useQuery({ queryKey: ['gap-family', country, family], queryFn: () => api.gapFamily(country, family), staleTime: Infinity, retry: false })
  if (detail.isPending) return <p className="text-muted">Loading {family}…</p>
  if (detail.error) return <StateMessage tone="error">{detail.error.message}</StateMessage>
  const d = detail.data
  return (
    <Panel className="animate-rise space-y-4 border-primary-100 bg-linear-to-r from-primary-50 via-surface to-secondary-50 p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-60 flex-1 space-y-1">
          <h3 className="text-h3 font-bold text-ink-strong">{d.family} in {d.country}</h3>
          <p className="text-body">
            {d.source !== 'saved'
              ? <>{cov(d.coverage_pct)} covered, about <b>{fmt(d.missing)}</b> people missing · rank {d.rank || '–'} of {d.of} by people missing</>
              : <>0% covered, <b>0</b> people missing <span className="text-muted">· the numbers need Trino</span></>}
          </p>
          {d.over_estimate && <p className="flex gap-1.5 text-small text-warning-600"><CircleAlert size={14} className="mt-0.5 shrink-0" aria-hidden /> More profiles than the estimate: the estimate may be low or profiles over-tagged.</p>}
          <p className="text-small text-muted">{d.definition}</p>
        </div>
        <button type="button" className={PRIMARY} onClick={() => onSearch(d.need, d.place)}>
          Choose a source for this <ArrowRight size={16} aria-hidden />
        </button>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="space-y-2">
          <h4 className="text-small font-semibold text-muted">We will search for</h4>
          <div className="flex flex-wrap gap-1.5">{d.roles.map((r) => <span key={r} className="rounded-full bg-surface px-2.5 py-0.5 text-small text-primary-700 shadow-low">{r}</span>)}</div>
          <h4 className="pt-1 text-small font-semibold text-muted">Where to look first</h4>
          <ul className="list-disc space-y-0.5 pl-5 text-small text-body">{d.look_first.map((l) => <li key={l}>{l}</li>)}</ul>
        </div>
        <div className="space-y-2">
          <h4 className="text-small font-semibold text-muted">Sources we already know ({d.known.length})</h4>
          {d.known.length === 0 ? (
            <p className="text-small text-muted">None yet: a blank sheet for the search.</p>
          ) : (
            <ul className="max-h-64 space-y-1.5 overflow-y-auto pr-1">{d.known.map((k) => <KnownRow key={`${k.name}|${k.url}`} source={k} />)}</ul>
          )}
        </div>
      </div>
    </Panel>
  )
}

function KnownRow({ source }: { source: KnownSource }) {
  return (
    <li className="rounded-md bg-surface px-3 py-2 text-small shadow-low">
      <div className="flex flex-wrap items-center gap-2">
        {source.url && /^https:\/\//.test(source.url) ? (
          <a href={source.url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 font-semibold text-action hover:underline">
            {source.name} <ExternalLink size={11} aria-hidden />
          </a>
        ) : (
          <span className="font-semibold text-ink">{source.name}</span>
        )}
        <span className={`${PILL} ${KIND[source.kind]}`}>{source.status}</span>
      </div>
      {(source.state || source.access) && <div className="mt-0.5 text-muted">{[source.state, source.access].filter(Boolean).join(' · ')}</div>}
    </li>
  )
}
