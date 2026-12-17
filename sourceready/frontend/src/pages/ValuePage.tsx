import { useQuery } from '@tanstack/react-query'
import { CircleHelp, UserCheck, UserPlus, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { PRIMARY } from '../components/buttons'
import ProfileCard from '../components/ProfileCard'
import Steps from '../components/Steps'
import { KeyMetrics, LoadingState, Panel, SectionTitle, StateMessage, Tag } from '../components/ui'
import { api } from '../lib/api'
import { useJourney } from '../lib/journey'
import type { ValueResult } from '../lib/types'

const VALUES = {
  high: { label: 'High value', className: 'bg-success-50' },
  medium: { label: 'Some value', className: 'bg-warning-100' },
  low: { label: 'Low value', className: 'bg-error-100' },
}
const n = (x: number) => x.toLocaleString('en-US')

export default function ValuePage() {
  const { journey, update } = useJourney()
  const places = useQuery({ queryKey: ['value-places'], queryFn: api.valuePlaces })
  const [picked, setPicked] = useState<string | null>(null)
  const known = places.data?.find((p) => p.toLowerCase() === journey?.place?.trim().toLowerCase())
  const place = known ?? null
  const texas = journey?.example === 'Texas licences'
  const invented = !!journey?.sample?.invented && !texas
  const ready = !!journey?.sample && !!journey.columns

  const live = useQuery({
    queryKey: ['value', journey?.name, journey?.sample?.csv.length, JSON.stringify(journey?.columns), texas ? 'saved' : place],
    queryFn: () =>
      texas
        ? api.valueExample()
        : api.value({ csv: journey!.sample!.csv, place: place!, source_name: journey!.name, columns: journey!.columns! }),
    enabled: ready && !invented && !journey?.value && (texas || !!place),
    staleTime: Infinity,
    gcTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
  })
  useEffect(() => {
    if (live.data && !journey?.value) update({ value: live.data })
  }, [live.data, journey?.value, update])
  const value = journey?.value

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-h1 font-medium text-heading">What would this source add?</h1>
        <p className="text-muted">We compare its people with the profiles Draup already has.</p>
      </div>

      <Steps />

      {!ready ? (
        <StateMessage>
          Finish column mapping first, so we know which column holds the names. <Link to="/mapping" className="text-action hover:underline">Go to column mapping</Link>
        </StateMessage>
      ) : invented ? (
        <StateMessage>This saved example uses invented people, so there is nothing real to compare. Open the Texas licences example instead.</StateMessage>
      ) : value ? (
        <Result value={value} saved={texas} />
      ) : live.isFetching ? (
        <LoadingState title={`Comparing ${n(journey!.sample!.rows)} rows with Draup's profiles`} detail="You can open the other steps while this runs." expected="1 to 5 minutes" slowAfter={300} />
      ) : (
        <Panel className="space-y-3 px-4 py-4">
          {live.error && <p className="text-error-600">{live.error.message}</p>}
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault()
              const next = picked ?? place ?? 'United States'
              if (next === place) void live.refetch()
              else update({ place: next })
            }}
          >
            <label className="text-muted">
              Where do these people live?
              <select value={picked ?? place ?? 'United States'} onChange={(e) => setPicked(e.target.value)} className="block h-10 w-60 rounded-sm border border-line bg-surface px-2 text-body focus:border-focus">
                {places.data?.map((p) => <option key={p}>{p}</option>)}
              </select>
            </label>
            <button type="submit" className={PRIMARY}>{live.error ? 'Try again' : 'Compare with Draup'}</button>
          </form>
        </Panel>
      )}
    </div>
  )
}

function Result({ value, saved }: { value: ValueResult; saved: boolean }) {
  const verdict = VALUES[value.value]
  // A sample's counts can't share a scale with all of Draup's.
  const biggest = Math.max(...value.groups.flatMap((g) => [g.in_source, saved ? (g.in_draup ?? 0) : 0]), 1)
  const of = (x: number) => `${Math.round((100 * x) / value.compared)}%`
  return (
    <>
      <Panel className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-4">
        <span className={`rounded-sm px-3 py-1 text-h3 font-medium text-neutral-800 ${verdict.className}`}>{verdict.label}</span>
        <div className="min-w-60 flex-1">
          <p className="text-body">{value.reason}</p>
          <p className="text-muted">
            The true share of new people is between {value.new_low_pct}% and {value.new_high_pct}%.
            {value.fills.length > 0 && ` It also adds ${value.fills.map((f) => f.toLowerCase()).join(' and ')} to people we have.`}
          </p>
        </div>
        <Tag>{saved ? 'Full file, compared 17 Dec 2026' : value.sampled ? `Random ${n(value.compared)} of ${n(value.total)} people` : 'Compared live'}</Tag>
      </Panel>

      <KeyMetrics
        title={`${value.place}: people in this source`}
        metrics={value.counts_hidden ? [
          { label: 'People compared', value: n(value.compared), icon: Users, tone: 'indigo' },
          { label: 'Share that is new to Draup', value: `${value.new_low_pct}% to ${value.new_high_pct}%`, icon: UserPlus, tone: 'green' },
        ] : [
          { label: 'People compared', value: n(value.compared), icon: Users, tone: 'indigo' },
          { label: `Clearly new (${of(value.new)})`, value: n(value.new), icon: UserPlus, tone: 'green' },
          { label: `Likely in Draup already (${of(value.already)})`, value: n(value.already), icon: UserCheck, tone: 'yellow' },
          { label: `Same name, not sure (${of(value.unsure)})`, value: n(value.unsure), icon: CircleHelp, tone: 'orange' },
        ]}
      />

      <section>
        <SectionTitle>By job family</SectionTitle>
        <Panel className="space-y-4 px-4 py-4">
          <div className="flex gap-4 text-small text-body">
            <span className="flex items-center gap-2"><span className="size-3 rounded-sm bg-action" /> {saved ? 'In this source' : 'In this sample'}</span>
            {saved && !value.counts_hidden && <span className="flex items-center gap-2"><span className="size-3 rounded-sm bg-neutral-300" /> In Draup, {value.place}</span>}
          </div>
          {value.groups.map((g) => (
            <div key={g.label} className="grid gap-x-4 gap-y-1 sm:grid-cols-[260px_minmax(0,1fr)]">
              <div>
                <div className="font-medium text-ink">{g.job_family ?? g.label}</div>
                {g.job_family && <div className="text-small text-muted">{g.label}</div>}
              </div>
              <div className="space-y-1">
                <Bar width={g.in_source / biggest} className="bg-action" text={`${n(g.in_source)} · ${g.new_pct}% new`} />
                {g.in_draup !== null && (saved
                  ? <Bar width={g.in_draup / biggest} className="bg-neutral-300" text={n(g.in_draup)} />
                  : <p className="text-small text-muted">Draup has {n(g.in_draup)} in {value.place} today.</p>)}
              </div>
            </div>
          ))}
          <p className="text-small text-muted">Job families are Draup's own names, taken from the profiles it already has for the same work.</p>
        </Panel>
      </section>

      {value.breakdowns.length > 0 && (
        <div className="grid gap-6 lg:grid-cols-2">
          {value.breakdowns.map((b) => (
            <section key={b.title}>
              <SectionTitle>By {b.title.toLowerCase()}</SectionTitle>
              <Panel className="space-y-3 px-4 py-4">
                {b.items.map((item) => (
                  <div key={item.label}>
                    <div className="flex justify-between gap-4 text-body">
                      <span className="text-ink">{item.label}</span>
                      <span className="shrink-0">{n(item.in_source)} · {item.new_pct}% new</span>
                    </div>
                    <div className="mt-1 h-2 rounded-sm bg-neutral-100">
                      <div className="h-full rounded-sm bg-action" style={{ width: `${(100 * item.in_source) / b.items[0].in_source}%` }} />
                    </div>
                  </div>
                ))}
                {b.others > 0 && <p className="text-small text-muted">And {n(b.others)} more.</p>}
              </Panel>
            </section>
          ))}
        </div>
      )}

      {value.card && (
        <section>
          <SectionTitle>How a person would look on Draup</SectionTitle>
          <ProfileCard card={value.card} invented={saved} />
        </section>
      )}

      <section>
        <SectionTitle>Which details it adds</SectionTitle>
        <Panel>
          {value.have.some((h) => h.of > 0) && (
            <ul className="border-b border-divider">
              {value.have.filter((h) => h.label !== 'Licence number' || value.brings.includes(h.label)).map((h) => (
                <li key={h.label} className="grid items-center gap-x-4 border-t border-divider px-4 py-2 first:border-t-0 sm:grid-cols-[180px_minmax(0,1fr)]">
                  <span className="font-medium text-ink">{h.label}</span>
                  <span className="text-body">
                    Draup already has this for {n(h.have)} of the {n(h.of)} people we likely have
                    {value.fills.includes(h.label) && <span className="ml-2 rounded-sm bg-success-50 px-2 py-0.5 text-small text-neutral-800">This source fills it</span>}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <div className="space-y-1 px-4 py-3 text-body">
            <p><span className="text-muted">It gives</span> {value.brings.join(', ')}</p>
            {value.missing.length > 0 && <p><span className="text-muted">It doesn't give</span> {value.missing.join(', ')}</p>}
          </div>
        </Panel>
      </section>

      <details className="rounded-sm border border-divider bg-surface px-4 py-3">
        <summary className="cursor-pointer text-action">How we counted</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-body">
          <li><b>Clearly new:</b> nobody in Draup has the same first and last name there. Someone stored only under a metro area in another state can be missed.</li>
          <li><b>Likely in Draup already:</b> someone has the same name and the same kind of job there. Some of these match by chance.</li>
          <li><b>Same name, not sure:</b> the name matches, but the job doesn't show it is the same person.</li>
          <li>A nickname, such as Bill for William, can make someone look new.</li>
          {value.counts_hidden && <li>Draup's own counts are left out of this copy.</li>}
          {value.left_out.map((l) => <li key={l.label}>Left out: {n(l.count)} rows. {l.label}.</li>)}
        </ul>
      </details>

      <div className="flex justify-end">
        <Link to="/decision" className={PRIMARY}>Continue to the decision</Link>
      </div>
    </>
  )
}

function Bar({ width, className, text }: { width: number; className: string; text: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className={`h-4 rounded-sm ${className}`} style={{ width: `${Math.max(width * 80, 0.5)}%` }} />
      <span className="text-small text-body">{text}</span>
    </div>
  )
}
