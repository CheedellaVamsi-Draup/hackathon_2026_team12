import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Bookmark, Check, Compass, ExternalLink, Library, MapPin, Search, TriangleAlert, Users } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { chip, INPUT, PRIMARY } from '../components/buttons'
import AgentTeam from '../components/AgentTeam'
import { CountryStep, FamilyStep } from '../components/GapFinder'
import SourceCatalogue from '../components/SourceCatalogue'
import { LoadingState, PageHeader, Panel, SectionTitle, StateMessage, Tag } from '../components/ui'
import { api } from '../lib/api'
import { useJourney } from '../lib/journey'
import type { RecommendedSource } from '../lib/types'

const KINDS = { official_file: 'Official file', official_api: 'Official API', public_directory: 'Public directory', association: 'Association', data_vendor: 'Data vendor' }
const ACCESS = {
  opens: { label: 'Link opens', className: 'border-success-100 bg-success-50 text-success-600' },
  needs_permission: { label: 'Refuses bots', className: 'border-warning-100 bg-warning-50 text-warning-600' },
  not_confirmed: { label: 'Link not confirmed', className: 'border-line bg-neutral-50 text-neutral-600' },
}

export default function RecommendPage() {
  const [params, setParams] = useSearchParams()
  const need = params.get('need') ?? ''
  const place = params.get('place') ?? ''
  // The gap finder: the country measured, the family chosen, and whether only frontline jobs count.
  const country = params.get('country') ?? ''
  const family = params.get('family') ?? ''
  const frontline = params.get('jobs') !== 'all'
  // The other way in: choosing a known source from the team's catalogue.
  const catalogue = params.get('view') === 'catalogue'
  // The open tab. Without one, the furthest the person has got.
  const tab = (params.get('tab') as Tab | null) ?? (need ? 'source' : family ? 'family' : 'country')
  // Changes some of the address bar's values and keeps the rest.
  const change = (values: Record<string, string>) =>
    setParams((now) => {
      const next = new URLSearchParams(now)
      Object.entries(values).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)))
      return next
    })
  const examples = useQuery({ queryKey: ['recommend-examples'], queryFn: api.recommendExamples })
  const example = examples.data?.find((e) => e.need === need && e.place === place)
  const live = useQuery({
    queryKey: ['recommend', need, place],
    queryFn: () => api.recommend(need, place),
    enabled: need !== '' && examples.isFetched && !example,
    staleTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
  })
  const shown = example ?? live.data

  return (
    <div className="space-y-8">
      <PageHeader step={1} title="Which people do you need?">
        Start from where our data is thin, or choose from the sources the team already knows. Already have a link?{' '}
        <Link to="/harvest" className="font-semibold text-action hover:underline">Check it directly</Link>.
      </PageHeader>

      <ModeSwitch catalogue={catalogue} onChange={(c) => change({ view: c ? 'catalogue' : '' })} />

      {catalogue ? (
        <SourceCatalogue picked={params.get('pick') ?? ''} onPick={(id) => change({ pick: id })} />
      ) : <>
      <Tabs
        tab={tab}
        tabs={[
          { id: 'country', label: 'Country', value: country, done: country !== '' },
          { id: 'family', label: 'Job family', value: family, done: family !== '', disabled: country === '' },
          { id: 'source', label: 'Source', value: need, done: false },
        ]}
        onTab={(t) => change({ tab: t })}
      />

      {tab === 'country' && (
        <CountryStep
          country={country}
          frontline={frontline}
          onFrontline={(f) => change({ jobs: f ? '' : 'all', family: '', run: '' })}
          onMeasure={(c) => change({ country: c, family: '', run: '', tab: 'country' })}
          onNext={() => change({ tab: 'family' })}
        />
      )}
      {tab === 'family' && (
        <FamilyStep
          country={country}
          family={family}
          frontline={frontline}
          onFamily={(f) => change({ family: f, run: '' })}
          onSearch={(n, p) => change({ need: n, place: p, tab: 'source' })}
          onBack={() => change({ tab: 'country' })}
        />
      )}
      {tab === 'source' && <>
      <AgentTeam country={country} family={family} run={params.get('run') ?? ''} onRun={(r) => change({ run: r })} />
      <Panel className="relative overflow-hidden p-5 sm:p-6">
        <div aria-hidden className="pointer-events-none absolute -top-24 -right-16 size-64 rounded-full bg-linear-to-br from-primary-100 to-secondary-100 opacity-60 blur-3xl" />
        <div className="relative space-y-5">
          <div>
            <SectionTitle>Quick search</SectionTitle>
            <p className="-mt-1 text-small text-muted">One fast AI search, without the team's checks. Good for any group of people and place.</p>
            {family && country && (
              <p className="-mt-1 flex flex-wrap items-center gap-x-2 text-body text-muted">
                <span>For <b className="text-ink">{family}</b> in <b className="text-ink">{country}</b>.</span>
                <button type="button" className="font-semibold text-action hover:underline" onClick={() => change({ tab: 'family' })}>Change the family</button>
              </p>
            )}
          </div>
          <NeedForm key={`${need}|${place}`} need={need} place={place} busy={live.isFetching} onFind={(n, p) => change({ need: n, place: p })} />
          <div className="flex flex-wrap items-center gap-2 border-t border-divider pt-4">
            <span className="mr-1 inline-flex items-center gap-1.5 text-small font-semibold text-muted"><Bookmark size={14} aria-hidden /> Saved examples</span>
            {examples.data?.map((e) => (
              <button key={e.need + e.place} type="button" aria-pressed={e === example} className={chip(e === example)} onClick={() => change({ need: e.need, place: e.place })}>
                {e.need}, {e.place}
              </button>
            ))}
            {examples.error && <span className="text-small text-error-600">Could not load them: {examples.error.message}</span>}
          </div>
        </div>
      </Panel>

      <div aria-live="polite" className="space-y-6">
        {live.isFetching ? (
          <LoadingState title="Searching the web and opening each source" detail={[need, place].filter(Boolean).join(', ')} expected="20 to 60 seconds" />
        ) : live.error ? (
          <StateMessage tone="error">{live.error.message}</StateMessage>
        ) : shown ? (
          shown.sources.length ? (
            <section className="animate-rise">
              <SectionTitle>Best sources to check first</SectionTitle>
              <ol className="space-y-3">{shown.sources.map((s, i) => <SourceCard key={s.url} source={s} rank={i + 1} need={need} place={place} />)}</ol>
              <p className="mt-3 text-small text-muted">Found by AI on the web. Official files come first. Read each source's terms before using it.</p>
            </section>
          ) : (
            <StateMessage>We found no source for this. Try a broader group of people or place.</StateMessage>
          )
        ) : (
          <StateMessage>Choose a job family first, or say who you need and where, or open a saved example.</StateMessage>
        )}
      </div>
      </>}
      </>}
    </div>
  )
}

type Tab = 'country' | 'family' | 'source'

/** Two ways into step 1: find a gap and search for it, or choose a known source from the catalogue. */
function ModeSwitch({ catalogue, onChange }: { catalogue: boolean; onChange: (catalogue: boolean) => void }) {
  const modes = [
    { on: false, icon: Compass, label: 'Find a gap', hint: 'Country, job family, then search' },
    { on: true, icon: Library, label: 'Source catalogue', hint: 'Choose a dataset the team has researched' },
  ]
  return (
    <div role="tablist" aria-label="How to find a source" className="grid gap-1 rounded-xl border border-line/80 bg-surface/70 p-1.5 shadow-low sm:inline-grid sm:grid-cols-2">
      {modes.map(({ on, icon: Icon, label, hint }) => {
        const active = on === catalogue
        return (
          <button
            key={label}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(on)}
            className={`flex items-center gap-3 rounded-lg px-4 py-2.5 text-left transition ${active ? 'bg-linear-to-r from-primary-500 to-secondary-500 text-surface shadow-mid' : 'text-body hover:bg-primary-50 hover:text-action'}`}
          >
            <Icon size={18} className="shrink-0" aria-hidden />
            <span>
              <span className="block font-semibold">{label}</span>
              <span className={`block text-small ${active ? 'text-surface/85' : 'text-muted'}`}>{hint}</span>
            </span>
          </button>
        )
      })}
    </div>
  )
}

/** The three tabs of Find a source: Country, then Job family, then Source. */
function Tabs({ tab, tabs, onTab }: {
  tab: Tab
  tabs: { id: Tab; label: string; value: string; done: boolean; disabled?: boolean }[]
  onTab: (t: Tab) => void
}) {
  return (
    <nav aria-label="Find a source" className="grid gap-2 sm:grid-cols-3">
      {tabs.map((t, i) => {
        const active = t.id === tab
        return (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={active}
            disabled={t.disabled}
            onClick={() => onTab(t.id)}
            className={`flex min-w-0 items-center gap-3 rounded-lg border px-4 py-3 text-left transition disabled:cursor-not-allowed disabled:opacity-50 ${
              active ? 'border-primary-300 bg-surface shadow-mid ring-4 ring-primary-100' : 'border-line/80 bg-surface/70 hover:border-primary-200 hover:bg-surface'
            }`}
          >
            <span className={`flex size-8 shrink-0 items-center justify-center rounded-full text-small font-bold ${
              active ? 'bg-linear-to-br from-primary-500 to-secondary-500 text-surface' : t.done ? 'bg-success-50 text-success-600' : 'bg-neutral-50 text-neutral-500'
            }`}
            >
              {t.done && !active ? <Check size={14} strokeWidth={3} aria-label="done" /> : i + 1}
            </span>
            <span className="min-w-0">
              <span className={`block font-semibold ${active ? 'text-action' : 'text-heading'}`}>{t.label}</span>
              <span className="block truncate text-small text-muted">{t.value || (t.disabled ? 'Choose a country first' : 'Not chosen yet')}</span>
            </span>
          </button>
        )
      })}
    </nav>
  )
}

function NeedForm({ need, place, busy, onFind }: { need: string; place: string; busy: boolean; onFind: (need: string, place: string) => void }) {
  const [who, setWho] = useState(need)
  const [where, setWhere] = useState(place)
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault()
        if (who.trim().length > 1) onFind(who.trim(), where.trim())
      }}
    >
      <label className="min-w-60 flex-[2] text-small font-semibold text-ink">
        <span className="inline-flex items-center gap-1.5"><Users size={14} className="text-action" aria-hidden /> People</span>
        <input value={who} maxLength={200} placeholder="Licensed electricians" onChange={(e) => setWho(e.target.value)} className={INPUT} />
      </label>
      <label className="min-w-40 flex-1 text-small font-semibold text-ink">
        <span className="inline-flex items-center gap-1.5"><MapPin size={14} className="text-action" aria-hidden /> Place</span>
        <input value={where} maxLength={80} placeholder="Texas" onChange={(e) => setWhere(e.target.value)} className={INPUT} />
      </label>
      <button type="submit" className={`${PRIMARY} h-[2.875rem]`} disabled={busy || who.trim().length < 2}>
        <Search size={16} aria-hidden /> {busy ? 'Searching…' : 'Find sources'}
      </button>
    </form>
  )
}

function SourceCard({ source, rank, need, place }: { source: RecommendedSource; rank: number; need: string; place: string }) {
  const { start } = useJourney()
  const navigate = useNavigate()
  const access = ACCESS[source.access]
  return (
    <li>
      <Panel className="group flex flex-wrap items-start gap-x-5 gap-y-3 p-5 transition hover:-translate-y-0.5 hover:border-primary-200 hover:shadow-mid">
        <span className={`flex size-10 shrink-0 items-center justify-center rounded-full font-display text-h3 font-bold ${rank === 1 ? 'bg-linear-to-br from-primary-500 to-secondary-500 text-surface shadow-mid' : 'bg-primary-50 text-action'}`}>
          {rank}
        </span>
        <div className="min-w-60 flex-1 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-h3 font-bold text-ink-strong">{source.name}</h3>
            <Tag>{KINDS[source.kind]}</Tag>
            {source.already_collected ? (
              <Tag>Already in Draup</Tag>
            ) : (
              <span className={`inline-flex min-h-6 items-center rounded-full border px-2.5 text-small font-medium ${access.className}`}>{access.label}</span>
            )}
          </div>
          <p className="text-body">{source.why}</p>
          <dl className="grid gap-1 text-body sm:grid-cols-[4.5rem_minmax(0,1fr)]">
            <dt className="text-small font-semibold text-muted sm:pt-0.5">Covers</dt>
            <dd>{source.covers}{source.size && ` · ${source.size}`}</dd>
            {source.fields.length > 0 && (
              <>
                <dt className="text-small font-semibold text-muted sm:pt-0.5">Gives</dt>
                <dd className="flex flex-wrap gap-1.5">{source.fields.map((f) => <span key={f} className="rounded-full bg-primary-50 px-2 py-0.5 text-small text-primary-700">{f}</span>)}</dd>
              </>
            )}
          </dl>
          {source.watch_out && (
            <p className="flex gap-2 rounded-md bg-warning-50 px-3 py-2 text-body">
              <TriangleAlert size={16} className="mt-1 shrink-0 text-warning-600" aria-hidden /> {source.watch_out}
            </p>
          )}
          {/^https?:\/\//i.test(source.url) && (
            <a href={source.url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 text-small break-all text-action hover:underline">
              <ExternalLink size={12} className="shrink-0" aria-hidden /> {source.url}
            </a>
          )}
        </div>
        <button
          type="button"
          className={PRIMARY}
          onClick={() => {
            start({ name: source.name, url: source.url, need, place })
            navigate(`/harvest?url=${encodeURIComponent(source.url)}`)
          }}
        >
          Check this source <ArrowRight size={16} className="transition group-hover:translate-x-0.5" aria-hidden />
        </button>
      </Panel>
    </li>
  )
}
