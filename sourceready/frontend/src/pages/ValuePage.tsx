import { useQuery } from '@tanstack/react-query'
import { ArrowRight, ChevronDown, CircleHelp, Info, MapPin, Scale, UserCheck, UserPlus, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { INPUT, PRIMARY } from '../components/buttons'
import ProfileCard from '../components/ProfileCard'
import { KeyMetrics, LoadingState, NextBar, PageHeader, Panel, SectionTitle, StateMessage, Tag } from '../components/ui'
import { api } from '../lib/api'
import { useJourney } from '../lib/journey'
import type { ValueResult } from '../lib/types'

const VALUES = {
  high: { label: 'High value', className: 'border-success-100 bg-success-50 text-success-600', glow: 'from-success-50' },
  medium: { label: 'Some value', className: 'border-warning-100 bg-warning-50 text-warning-600', glow: 'from-warning-50' },
  low: { label: 'Low value', className: 'border-error-100 bg-error-50 text-error-600', glow: 'from-error-50' },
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
    <div className="space-y-8">
      <PageHeader step={4} title="What would this source add?">
        We compare its people with the profiles Draup already has.
      </PageHeader>

      {!ready ? (
        <StateMessage>
          Finish column mapping first, so we know which column holds the names. <Link to="/mapping" className="font-semibold text-action hover:underline">Go to column mapping</Link>
        </StateMessage>
      ) : invented ? (
        <StateMessage>This saved example uses invented people, so there is nothing real to compare. Open the Texas licences example instead.</StateMessage>
      ) : value ? (
        <Result value={value} saved={texas} />
      ) : live.isFetching ? (
        <LoadingState title={`Comparing ${n(journey!.sample!.rows)} rows with Draup's profiles`} detail="You can open the other steps while this runs." expected="1 to 5 minutes" slowAfter={300} />
      ) : (
        <Panel className="space-y-4 p-5 sm:p-6">
          {live.error && <p className="rounded-md bg-error-50 px-3 py-2 text-error-600">{live.error.message}</p>}
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault()
              const next = picked ?? place ?? 'United States'
              if (next === place) void live.refetch()
              else update({ place: next })
            }}
          >
            <label className="w-full max-w-xs text-small font-semibold text-ink">
              <span className="inline-flex items-center gap-1.5"><MapPin size={14} className="text-action" aria-hidden /> Where do these people live?</span>
              <select value={picked ?? place ?? 'United States'} onChange={(e) => setPicked(e.target.value)} className={`${INPUT} h-[2.875rem] font-normal`}>
                {places.data?.map((p) => <option key={p}>{p}</option>)}
              </select>
            </label>
            <button type="submit" className={`${PRIMARY} h-[2.875rem]`}><Scale size={16} aria-hidden /> {live.error ? 'Try again' : 'Compare with Draup'}</button>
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
      <Panel className={`animate-rise space-y-3 bg-linear-to-br ${verdict.glow} via-surface to-surface p-5 sm:p-6`}>
        <div className="flex flex-wrap items-center gap-2">
          <span className={`inline-flex items-center rounded-full border px-4 py-1.5 font-display text-h3 font-bold ${verdict.className}`}>{verdict.label}</span>
          <span className="ml-auto"><Tag>{saved ? 'Full file, compared 17 Dec 2026' : value.sampled ? `Random ${n(value.compared)} of ${n(value.total)} people` : 'Compared live'}</Tag></span>
        </div>
        <div className="max-w-3xl space-y-1">
          <p className="text-h3 font-normal text-ink">{value.reason}</p>
          <p className="text-muted">
            The true share of new people is between {value.new_low_pct}% and {value.new_high_pct}%.
            {value.fills.length > 0 && ` It also adds ${value.fills.map((f) => f.toLowerCase()).join(' and ')} to people we have.`}
          </p>
        </div>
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
        <Panel className="space-y-5 p-5 sm:p-6">
          <div className="flex flex-wrap gap-4 text-small font-medium text-body">
            <span className="flex items-center gap-2"><span className="size-3 rounded-full bg-linear-to-r from-primary-400 to-secondary-500" /> {saved ? 'In this source' : 'In this sample'}</span>
            {saved && !value.counts_hidden && <span className="flex items-center gap-2"><span className="size-3 rounded-full bg-neutral-200" /> In Draup, {value.place}</span>}
          </div>
          {value.groups.map((g) => (
            <div key={g.label} className="grid gap-x-4 gap-y-1 sm:grid-cols-[260px_minmax(0,1fr)]">
              <div>
                <div className="font-semibold text-ink">{g.job_family ?? g.label}</div>
                {g.job_family && <div className="text-small text-muted">{g.label}</div>}
              </div>
              <div className="space-y-1">
                 <Bar width={g.in_source / biggest} className="bg-linear-to-r from-primary-400 to-secondary-500" text={`${n(g.in_source)} · ${g.new_pct}% new`} />
                {g.in_draup !== null && (saved
                  ? <Bar width={g.in_draup / biggest} className="bg-neutral-200" text={n(g.in_draup)} />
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
              <Panel className="space-y-4 p-5">
                {b.items.map((item) => (
                  <div key={item.label}>
                    <div className="flex justify-between gap-4 text-body">
                      <span className="font-medium text-ink">{item.label}</span>
                      <span className="shrink-0 text-small text-muted"><span className="font-semibold text-body">{n(item.in_source)}</span> · {item.new_pct}% new</span>
                    </div>
                    <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-primary-50">
                      <div className="h-full rounded-full bg-linear-to-r from-primary-400 to-secondary-500" style={{ width: `${(100 * item.in_source) / b.items[0].in_source}%` }} />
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
                <li key={h.label} className="grid items-center gap-x-4 gap-y-1 border-t border-divider px-5 py-3 first:border-t-0 sm:grid-cols-[180px_minmax(0,1fr)]">
                  <span className="font-semibold text-ink">{h.label}</span>
                  <span className="text-body">
                    Draup already has this for {n(h.have)} of the {n(h.of)} people we likely have
                    {value.fills.includes(h.label) && <span className="ml-2 inline-flex rounded-full border border-success-100 bg-success-50 px-2.5 py-0.5 text-small font-semibold text-success-600">This source fills it</span>}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <div className="space-y-3 px-5 py-4 text-body">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-small font-semibold text-muted">It gives</span>
              {value.brings.map((b) => <span key={b} className="rounded-full border border-success-100 bg-success-50/60 px-2.5 py-0.5 text-small font-medium text-ink">{b}</span>)}
            </div>
            {value.missing.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="mr-1 text-small font-semibold text-muted">It doesn't give</span>
                {value.missing.map((m) => <span key={m} className="rounded-full border border-line bg-neutral-50 px-2.5 py-0.5 text-small font-medium text-muted">{m}</span>)}
              </div>
            )}
          </div>
        </Panel>
      </section>

      <details className="group rounded-lg border border-line/80 bg-surface px-5 py-4 shadow-low">
        <summary className="flex cursor-pointer items-center gap-2 font-semibold text-action">
          <Info size={16} aria-hidden /> How we counted
          <ChevronDown size={16} className="ml-auto transition group-open:rotate-180" aria-hidden />
        </summary>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-body marker:text-primary-300">
          <li><b>Clearly new:</b> nobody in Draup has the same first and last name there. Someone stored only under a metro area in another state can be missed.</li>
          <li><b>Likely in Draup already:</b> someone has the same name and the same kind of job there. Some of these match by chance.</li>
          <li><b>Same name, not sure:</b> the name matches, but the job doesn't show it is the same person.</li>
          <li>A nickname, such as Bill for William, can make someone look new.</li>
          {value.counts_hidden && <li>Draup's own counts are left out of this copy.</li>}
          {value.left_out.map((l) => <li key={l.label}>Left out: {n(l.count)} rows. {l.label}.</li>)}
        </ul>
      </details>

      <NextBar>
        <p className="flex-1 basis-60 text-body">That's the value. Last step: put it all together into a decision.</p>
        <Link to="/decision" className={PRIMARY}>Continue to the decision <ArrowRight size={16} aria-hidden /></Link>
      </NextBar>
    </>
  )
}

function Bar({ width, className, text }: { width: number; className: string; text: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className={`h-3.5 rounded-full ${className}`} style={{ width: `${Math.max(width * 80, 0.5)}%` }} />
      <span className="text-small font-medium whitespace-nowrap text-body">{text}</span>
    </div>
  )
}
