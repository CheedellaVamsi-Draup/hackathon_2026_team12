import { useQuery } from '@tanstack/react-query'
import { TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { PRIMARY } from '../components/buttons'
import Steps from '../components/Steps'
import { LoadingState, Panel, SectionTitle, StateMessage, Tag } from '../components/ui'
import { api } from '../lib/api'
import { useJourney } from '../lib/journey'
import type { RecommendedSource } from '../lib/types'

const KINDS = { official_file: 'Official file', official_api: 'Official API', public_directory: 'Public directory', association: 'Association', data_vendor: 'Data vendor' }
const ACCESS = {
  opens: { label: 'Link opens', className: 'bg-success-50' },
  needs_permission: { label: 'Refuses bots', className: 'bg-warning-100' },
  not_confirmed: { label: 'Link not confirmed', className: 'bg-neutral-100' },
}
const INPUT = 'w-full rounded-sm border border-line bg-surface px-3 py-2 text-body outline-none focus:border-focus'

export default function RecommendPage() {
  const [params, setParams] = useSearchParams()
  const need = params.get('need') ?? ''
  const place = params.get('place') ?? ''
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
    <div className="space-y-6">
      <div>
        <h1 className="text-h1 font-medium text-heading">Which people do you need?</h1>
        <p className="text-muted">We look for sources that list them. Already have a link? <Link to="/harvest" className="text-action hover:underline">Check it directly</Link>.</p>
      </div>

      <Steps />

      <Panel className="space-y-3 px-4 py-4">
        <NeedForm key={`${need}|${place}`} need={need} place={place} busy={live.isFetching} onFind={(n, p) => setParams({ need: n, place: p })} />
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-muted">Saved examples</span>
          {examples.data?.map((e) => (
            <button
              key={e.need + e.place}
              type="button"
              className={`rounded-sm border px-2 py-1 text-small hover:bg-surface-hover ${e === example ? 'border-action text-action' : 'border-line text-body'}`}
              onClick={() => setParams({ need: e.need, place: e.place })}
            >
              {e.need}, {e.place}
            </button>
          ))}
        </div>
      </Panel>

      <div aria-live="polite" className="space-y-6">
        {live.isFetching ? (
          <LoadingState title="Searching the web and opening each source" detail={[need, place].filter(Boolean).join(', ')} expected="20 to 60 seconds" />
        ) : live.error ? (
          <StateMessage tone="error">{live.error.message}</StateMessage>
        ) : shown ? (
          shown.sources.length ? (
            <section>
              <SectionTitle>Best sources to check first</SectionTitle>
              <Panel>
                <ol>{shown.sources.map((s, i) => <SourceRow key={s.url} source={s} rank={i + 1} need={need} place={place} />)}</ol>
              </Panel>
              <p className="mt-1 text-small text-muted">Found by AI on the web. Official files come first. Read each source's terms before using it.</p>
            </section>
          ) : (
            <StateMessage>We found no source for this. Try a broader group of people or place.</StateMessage>
          )
        ) : (
          <StateMessage>Say who you need and where, or open a saved example.</StateMessage>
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
      <label className="min-w-60 flex-[2] text-muted">
        People
        <input value={who} maxLength={200} placeholder="Licensed electricians" onChange={(e) => setWho(e.target.value)} className={INPUT} />
      </label>
      <label className="min-w-40 flex-1 text-muted">
        Place
        <input value={where} maxLength={80} placeholder="Texas" onChange={(e) => setWhere(e.target.value)} className={INPUT} />
      </label>
      <button type="submit" className={PRIMARY} disabled={busy || who.trim().length < 2}>{busy ? 'Searching…' : 'Find sources'}</button>
    </form>
  )
}

function SourceRow({ source, rank, need, place }: { source: RecommendedSource; rank: number; need: string; place: string }) {
  const { start } = useJourney()
  const navigate = useNavigate()
  const access = ACCESS[source.access]
  return (
    <li className="flex flex-wrap items-start gap-x-4 gap-y-2 border-t border-divider px-4 py-4 first:border-t-0">
      <span className="text-h3 font-medium text-muted">{rank}</span>
      <div className="min-w-60 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-h3 font-medium text-ink-strong">{source.name}</span>
          <Tag>{KINDS[source.kind]}</Tag>
          {source.already_collected ? <Tag>Already in Draup</Tag> : <span className={`rounded-sm px-2 py-0.5 text-small text-neutral-800 ${access.className}`}>{access.label}</span>}
        </div>
        <p className="text-body">{source.why}</p>
        <p className="text-body"><span className="text-muted">Covers</span> {source.covers}{source.size && ` · ${source.size}`}</p>
        {source.fields.length > 0 && <p className="text-body"><span className="text-muted">Gives</span> {source.fields.join(', ')}</p>}
        {source.watch_out && <p className="flex gap-2 text-body"><TriangleAlert size={16} className="mt-1 shrink-0 text-warning-600" /> {source.watch_out}</p>}
        {/^https?:\/\//i.test(source.url) && <a href={source.url} target="_blank" rel="noreferrer noopener" className="block break-all text-small text-action hover:underline">{source.url}</a>}
      </div>
      <button
        type="button"
        className={PRIMARY}
        onClick={() => {
          start({ name: source.name, url: source.url, need, place })
          navigate(`/harvest?url=${encodeURIComponent(source.url)}`)
        }}
      >
        Check this source
      </button>
    </li>
  )
}
