import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowRight, Bookmark, Bot, CalendarDays, CircleCheck, CircleX, Clock, ExternalLink, HardDrive, Hash, Link2, Minus, RefreshCw, Route, ShieldCheck, Timer, TriangleAlert, Users } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { chip, INPUT, PRIMARY, SECONDARY } from '../components/buttons'
import { KeyMetrics, LoadingState, NextBar, PageHeader, Panel, SectionTitle, StateMessage, Tag, type Metric } from '../components/ui'
import { api } from '../lib/api'
import { useJourney } from '../lib/journey'
import type { HarvestResult, Sample } from '../lib/types'


const RESULTS = {
  easy: { label: 'Can harvest', className: 'border-success-100 bg-success-50 text-success-600', glow: 'from-success-50' },
  medium: { label: 'Can harvest, needs more work', className: 'border-warning-100 bg-warning-50 text-warning-600', glow: 'from-warning-50' },
  blocked: { label: 'Needs permission', className: 'border-error-100 bg-error-50 text-error-600', glow: 'from-error-50' },
  wrong_page: { label: 'Not a list of people', className: 'border-line bg-neutral-50 text-neutral-600', glow: 'from-neutral-50' },
  unknown: { label: 'Could not check', className: 'border-line bg-neutral-50 text-neutral-600', glow: 'from-neutral-50' },
}
const STATUSES = {
  pass: { label: 'Pass', icon: CircleCheck, className: 'bg-success-50 text-success-600' },
  warn: { label: 'Warning', icon: TriangleAlert, className: 'bg-warning-50 text-warning-600' },
  fail: { label: 'Fail', icon: CircleX, className: 'bg-error-50 text-error-600' },
  not_checked: { label: 'Not checked', icon: Minus, className: 'bg-neutral-50 text-muted' },
}
const KINDS = { official_file: 'Official file', official_api: 'Official API', similar_source: 'Similar source' }
const FACTS: Record<string, Pick<Metric, 'icon' | 'tone'>> = {
  Size: { icon: HardDrive, tone: 'indigo' },
  People: { icon: Users, tone: 'indigo' },
  'Time per page': { icon: Timer, tone: 'yellow' },
  'Time per request': { icon: Timer, tone: 'yellow' },
  Effort: { icon: Clock, tone: 'green' },
  Updated: { icon: CalendarDays, tone: 'orange' },
  'How we collect it': { icon: Bot, tone: 'green' },
  Loaded: { icon: CalendarDays, tone: 'orange' },
}

/** The link or example being shown lives in the address bar, so Back and refresh keep it. */
export default function HarvestPage() {
  const [params, setParams] = useSearchParams()
  const url = params.get('url') ?? ''
  const exampleName = params.get('example') ?? ''
  const examples = useQuery({ queryKey: ['harvest-examples'], queryFn: api.harvestabilityExamples })
  const live = useQuery({
    queryKey: ['harvest', url],
    queryFn: () => api.checkHarvestability(url),
    enabled: url !== '',
    staleTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
  })
  const example = examples.data?.find((e) => e.name === exampleName)
  const shown = url ? live.data : example?.result

  const check = (link: string) => {
    if (link === url) void live.refetch()
    else setParams({ url: link })
  }

  return (
    <div className="space-y-8">
      <PageHeader step={2} title="Can we collect this source?">
        Paste a website, a page that lists people, or a file. We find the best way to get the data.
      </PageHeader>

      <Panel className="space-y-4 p-5 sm:p-6">
        <LinkForm key={url || example?.result.url || ''} initial={url || example?.result.url || ''} busy={live.isFetching} onCheck={check} />
        <div className="flex flex-wrap items-center gap-2 border-t border-divider pt-4">
          <span className="mr-1 inline-flex items-center gap-1.5 text-small font-semibold text-muted"><Bookmark size={14} aria-hidden /> Saved examples</span>
          {examples.data?.map((e) => (
            <button
              key={e.name}
              type="button"
              aria-pressed={!url && e.name === exampleName}
              className={chip(!url && e.name === exampleName)}
              onClick={() => setParams({ example: e.name })}
            >
              {e.name}
            </button>
          ))}
          {examples.error && <span className="text-small text-error-600">Could not load them: {examples.error.message}</span>}
        </div>
      </Panel>

      <div aria-live="polite" className="space-y-6">
        {live.isFetching ? (
          <LoadingState
            key={`${url} ${live.dataUpdatedAt} ${live.errorUpdatedAt}`}
            title="Opening the site, reading its pages and looking for better ways in"
            detail={<span className="break-all">{url}</span>}
            expected="10 to 60 seconds"
            slowAfter={75}
          />
        ) : url && live.error ? (
          <StateMessage tone="error">{live.error.message}</StateMessage>
        ) : shown ? (
          <Result
            key={`${shown.url} ${shown.checked_at}`}
            result={shown}
            saved={!url}
            invented={!url && !!example?.invented}
            onRecheck={() => check(shown.url)}
            onCheck={check}
            example={url ? undefined : exampleName}
          />
        ) : (
          <StateMessage>Paste a link above, or open a saved example to see a finished check.</StateMessage>
        )}
      </div>
    </div>
  )
}

/** Only web addresses become links, because these come from other sites and from the AI. */
function SafeLink({ url }: { url: string }) {
  if (!/^https?:\/\//i.test(url)) return null
  return (
    <a href={url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 text-small break-all text-action hover:underline">
      <ExternalLink size={12} className="shrink-0" aria-hidden /> {url}
    </a>
  )
}

function LinkForm({ initial, busy, onCheck }: { initial: string; busy: boolean; onCheck: (link: string) => void }) {
  const [link, setLink] = useState(initial)
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault()
        const typed = link.trim()
        if (typed) onCheck(/^[a-z][a-z0-9+.-]*:\/\//i.test(typed) ? typed : `https://${typed}`)
      }}
    >
      <label className="min-w-0 flex-1 basis-60 text-small font-semibold text-ink">
        <span className="inline-flex items-center gap-1.5"><Link2 size={14} className="text-action" aria-hidden /> Link to the source</span>
        <input
          value={link}
          maxLength={2000}
          inputMode="url"
          placeholder="https://example.com/people"
          onChange={(e) => setLink(e.target.value)}
          className={INPUT}
        />
      </label>
      <button type="submit" className={`${PRIMARY} h-[2.875rem]`} disabled={busy || !link.trim()}>
        <ShieldCheck size={16} aria-hidden /> {busy ? 'Checking…' : 'Check source'}
      </button>
    </form>
  )
}

function Result({ result, saved, invented, onRecheck, onCheck, example }: {
  result: HarvestResult
  saved: boolean
  invented: boolean
  onRecheck: () => void
  onCheck: (link: string) => void
  example?: string
}) {
  const { journey, start } = useJourney()
  const navigate = useNavigate()
  // The same source goes on to the next step: we take the sample, nobody has to add a file.
  // It is taken as soon as the result is there, so this step shows the fields that column mapping will get.
  const canContinue = result.result === 'easy' || result.result === 'medium'
  const sample = useQuery({
    queryKey: ['sample', example ?? result.url, result.checked_at],
    queryFn: (): Promise<{ sample: Sample } | { sampleProblem: string }> =>
      api.sample(example ? { example } : { url: result.url }).then((sample) => ({ sample }), (e: Error) => ({ sampleProblem: e.message })),
    enabled: canContinue && !result.needs_approval && (!saved || !!example),
    staleTime: Infinity,
  })
  const fields = sample.data && 'sample' in sample.data ? sample.data.sample : null
  const next = useMutation({
    mutationFn: async () => {
      const taken = sample.data ?? (await sample.refetch()).data
      return taken ?? { sampleProblem: 'We have no sample from this source.' }
    },
    onSuccess: (taken) => {
      const same = !!journey && !example && journey.url === result.url
      // Coming back to a source that was already sampled keeps its mapping and comparison.
      if (same && journey.sample && 'sampleProblem' in taken) start({ ...journey, harvest: result })
      else
        start({
          name: example ?? (same ? journey.name : new URL(result.url).hostname.replace(/^www\./, '')),
          url: result.url,
          example,
          need: same ? journey.need : undefined,
          place: same ? journey.place : undefined,
          harvest: result,
          ...taken,
        })
      navigate('/mapping')
    },
  })
  const [approved, setApproved] = useState(false)
  const verdict = RESULTS[result.result]
  const date = new Date(result.checked_at).toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })

  return (
    <>
      <Panel className={`animate-rise space-y-3 bg-linear-to-br ${verdict.glow} via-surface to-surface p-5 sm:p-6`}>
        <div className="flex flex-wrap items-center gap-2">
          <span className={`inline-flex items-center rounded-full border px-4 py-1.5 font-display text-h3 font-bold ${verdict.className}`}>{result.kind === 'file' && result.result === 'easy' ? 'Can download' : verdict.label}</span>
          {result.already_collected && <Tag>Already in Draup</Tag>}
          {result.needs_approval && <span className="inline-flex items-center rounded-full border border-warning-100 bg-warning-50 px-4 py-1.5 font-display text-h3 font-bold text-warning-600">Needs approval</span>}
          <span className="ml-auto">{invented ? <Tag>Invented example</Tag> : <Tag>{saved ? 'Saved result, ' : 'Checked '}{date}</Tag>}</span>
        </div>
        <div className="max-w-3xl space-y-1">
          {result.who && <p className="text-h3 font-semibold text-ink-strong">{result.who}</p>}
          <p className="text-body">{result.reason}</p>
          {result.similar_to && <p className="text-muted">Similar to {result.similar_to}, which Draup already collects.</p>}
        </div>
      </Panel>

      {result.route && (
        <section>
          <SectionTitle>Best way to get it</SectionTitle>
          <Panel className="space-y-4 p-5">
            <div className="flex flex-wrap items-center gap-3">
              <span className="flex size-9 items-center justify-center rounded-md bg-primary-50 text-action"><Route size={18} aria-hidden /></span>
              <span className="text-h3 font-bold text-ink-strong">{result.route.title}</span>
              <Tag>{result.route.owner}</Tag>
            </div>
            <ol className="space-y-2">
              {result.route.steps.map((step, i) => (
                <li key={step} className="flex gap-3 break-words text-body">
                  <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-primary-50 text-small font-bold text-action">{i + 1}</span>
                  <span className="pt-0.5">{step}</span>
                </li>
              ))}
            </ol>
            {result.route.link && <SafeLink url={result.route.link} />}
          </Panel>
        </section>
      )}

      {result.alternatives.length > 0 && (
        <section>
          <SectionTitle>Other ways to get this data</SectionTitle>
          <Panel>
            <ul>
              {result.alternatives.map((a) => (
                <li key={a.url} className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-divider px-5 py-4 transition first:border-t-0 hover:bg-surface-hover">
                  <div className="min-w-60 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-ink">{a.name}</span>
                      <Tag>{KINDS[a.kind]}</Tag>
                      {a.already_collected && <Tag>Already in Draup</Tag>}
                    </div>
                    <p className="text-body">{a.why}</p>
                    <SafeLink url={a.url} />
                    <p className="text-small text-muted">{a.opens ? 'We opened this link. ' : 'We could not confirm this link. '}Check its terms before using it.</p>
                  </div>
                  <button type="button" className={SECONDARY} onClick={() => onCheck(a.url)}>Check this <ArrowRight size={14} aria-hidden /></button>
                </li>
              ))}
            </ul>
          </Panel>
          <p className="mt-2 text-small text-muted">Suggested by AI. A person should confirm before we rely on it.</p>
        </section>
      )}

      {sample.isFetching && <LoadingState title="Reading the fields on this source" detail="They go to column mapping next." expected="5 seconds for a file, up to a minute for a website" slowAfter={90} />}
      {fields && (
        <section>
          <SectionTitle>Fields we will send to column mapping</SectionTitle>
          <Panel>
            <ul className="max-h-96 overflow-y-auto">
              {fields.columns.map((c) => (
                <li key={c.name} className="grid gap-x-4 border-t border-divider px-5 py-2.5 first:border-t-0 hover:bg-surface-hover sm:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
                  <span className="font-semibold break-words text-ink">{c.name}</span>
                  <span className="break-words text-body">{c.example ?? <span className="text-muted">Empty in the sample</span>}</span>
                </li>
              ))}
            </ul>
          </Panel>
          <p className="mt-2 text-small text-muted">{fields.columns.length} fields, with one example each. {fields.note}</p>
        </section>
      )}
      {sample.data && 'sampleProblem' in sample.data && !sample.isFetching && (
        <p className="text-body">We could not read its fields. {sample.data.sampleProblem} You can add a file in the next step.</p>
      )}

      {(result.fields.length > 0 || result.people.length > 0) && (
        <section>
          <SectionTitle>What we would get</SectionTitle>
          <Panel>
            {result.people.length > 0 && (
              <div className="overflow-x-auto border-b border-divider">
                <table className="w-full text-left text-general">
                  <thead className="bg-table-head text-muted">
                    <tr>{['Name', 'Job title', 'Company', 'Location'].map((h) => <th key={h} className="h-11 px-5 text-small font-semibold tracking-wide uppercase">{h}</th>)}</tr>
                  </thead>
                  <tbody>
                    {result.people.map((p, i) => (
                      <tr key={i} className="border-t border-divider align-top text-body transition hover:bg-surface-hover">
                        {[p.name, p.title, p.company, p.location].map((v, j) => <td key={j} className={`px-5 py-3 ${j === 0 ? 'font-medium text-ink' : ''}`}>{v || <span className="text-muted">Not shown</span>}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <ul className="flex flex-wrap gap-2 px-5 py-4">
              {result.fields.map((f) => (
                <li key={f.label} title={f.example ?? undefined} className="inline-flex items-center gap-1.5 rounded-full border border-success-100 bg-success-50/60 px-3 py-1 text-small font-medium text-ink">
                  <CircleCheck size={14} className="text-success-600" /> {f.label}
                </li>
              ))}
            </ul>
          </Panel>
          {result.read_by === 'ai' && !invented && <p className="mt-2 text-small text-muted">Read by AI. Every value shown was found on the pages we opened.</p>}
        </section>
      )}

      {result.facts.length > 0 && (
        <KeyMetrics
          title={result.already_collected ? 'How Draup gets it today' : 'Size and effort'}
          metrics={result.facts.filter((f) => f.label !== 'List found at').map((f) => ({ ...f, ...(FACTS[f.label] ?? { icon: Hash, tone: 'indigo' }) }))}
        />
      )}

      <section>
        <SectionTitle>What we checked</SectionTitle>
        <Panel>
          <ul>
            {result.checks.map((c) => {
              const { label, icon: Icon, className } = STATUSES[c.status]
              return (
                <li key={c.name} className="grid grid-cols-[28px_minmax(0,1fr)] items-start gap-x-3 gap-y-1 border-t border-divider px-5 py-3.5 first:border-t-0 sm:grid-cols-[28px_220px_minmax(0,1fr)]">
                  <span className={`flex size-7 items-center justify-center rounded-full ${className}`}><Icon size={15} role="img" aria-label={label} /></span>
                  <span className="pt-0.5 font-semibold text-ink">{c.name}</span>
                  <span className="col-start-2 break-words pt-0.5 text-body sm:col-start-3">{c.detail}</span>
                </li>
              )
            })}
          </ul>
        </Panel>
      </section>

      <NextBar>
        {canContinue && result.needs_approval ? (
          <label className="flex flex-1 basis-60 cursor-pointer items-center gap-3 font-medium text-ink">
            <input type="checkbox" className="size-4 accent-primary-500" checked={approved} onChange={(e) => setApproved(e.target.checked)} />
            Someone has approved collecting this file
          </label>
        ) : (
          <p className="flex-1 basis-60 text-body">
            {result.already_collected
              ? 'Draup already has this source. Continue only if you want to check its columns.'
              : canContinue
              ? fields ? `Next, we see where each of these ${fields.columns.length} fields goes.` : 'Next, we see where each field goes.'
              : result.result === 'blocked'
                ? 'Try one of the other ways above, or ask the site for written permission.'
                : result.result === 'wrong_page'
                  ? 'Find the page that lists people and check that link.'
                  : 'This does not mean the source is blocked.'}
          </p>
        )}
        {!invented && (
          <button type="button" className={result.result === 'unknown' ? PRIMARY : SECONDARY} onClick={onRecheck}>
            <RefreshCw size={14} aria-hidden /> {saved ? 'Check it live' : result.result === 'unknown' ? 'Try again' : 'Check again'}
          </button>
        )}
        {canContinue &&
          (result.needs_approval && !approved ? (
            <button type="button" className={PRIMARY} disabled>Continue to column mapping <ArrowRight size={16} aria-hidden /></button>
          ) : (
            <button type="button" className={PRIMARY} disabled={next.isPending} onClick={() => next.mutate()}>
              {next.isPending ? 'Reading the fields…' : 'Continue to column mapping'} <ArrowRight size={16} aria-hidden />
            </button>
          ))}
      </NextBar>
    </>
  )
}
