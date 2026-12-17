import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Bookmark, ExternalLink, MapPin, Search, TriangleAlert, Users } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { chip, INPUT, PRIMARY } from '../components/buttons'
import GapFinder from '../components/GapFinder'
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
  // Step 0 (the gap finder): the country measured and the family picked.
  const country = params.get('country') ?? ''
  const family = params.get('family') ?? ''
  const results = useRef<HTMLDivElement>(null)
  // Changes some of the address bar's values and keeps the rest.
  const change = (values: Record<string, string>) =>
    setParams((now) => {
      const next = new URLSearchParams(now)
      Object.entries(values).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)))
      return next
    })
  const search = (n: string, p: string) => {
    change({ need: n, place: p })
    window.setTimeout(() => results.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50)
  }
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
        Start from where our data is thin, or say who you need. Already have a link?{' '}
        <Link to="/harvest" className="font-semibold text-action hover:underline">Check it directly</Link>.
      </PageHeader>

      <GapFinder
        country={country}
        family={family}
        onCountry={(c) => change({ country: c, family: '' })}
        onFamily={(f) => change({ family: f })}
        onSearch={search}
      />

      <Panel className="relative overflow-hidden p-5 sm:p-6">
        <div aria-hidden className="pointer-events-none absolute -top-24 -right-16 size-64 rounded-full bg-linear-to-br from-primary-100 to-secondary-100 opacity-60 blur-3xl" />
        <div className="relative space-y-5">
          <SectionTitle>Search for sources</SectionTitle>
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

      <div ref={results} aria-live="polite" className="scroll-mt-6 space-y-6">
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
          <StateMessage>Say who you need and where, or open a saved example to see how it works.</StateMessage>
        )}
      </div>
    </div>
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
