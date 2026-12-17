import { useMutation, useQuery } from '@tanstack/react-query'
import { Bot, CalendarDays, CircleCheck, CircleX, Clock, HardDrive, Hash, Minus, Timer, TriangleAlert, Users } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { PRIMARY, SECONDARY } from '../components/buttons'
import Steps from '../components/Steps'
import { KeyMetrics, LoadingState, Panel, SectionTitle, StateMessage, Tag, type Metric } from '../components/ui'
import { api } from '../lib/api'
import { useJourney } from '../lib/journey'
import type { HarvestResult } from '../lib/types'


const RESULTS = {
  easy: { label: 'Can harvest', className: 'bg-success-50' },
  medium: { label: 'Can harvest, needs more work', className: 'bg-warning-100' },
  blocked: { label: 'Needs permission', className: 'bg-error-100' },
  wrong_page: { label: 'Not a list of people', className: 'bg-neutral-100' },
  unknown: { label: 'Could not check', className: 'bg-neutral-100' },
}
const STATUSES = {
  pass: { label: 'Pass', icon: CircleCheck, className: 'text-success-600' },
  warn: { label: 'Warning', icon: TriangleAlert, className: 'text-warning-600' },
  fail: { label: 'Fail', icon: CircleX, className: 'text-error-600' },
  not_checked: { label: 'Not checked', icon: Minus, className: 'text-muted' },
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
    <div className="space-y-6">
      <div>
        <h1 className="text-h1 font-medium text-heading">Can we collect this source?</h1>
        <p className="text-muted">Paste a website, a page that lists people, or a file. We find the best way to get the data.</p>
      </div>

      <Steps />

      <Panel className="space-y-3 px-4 py-4">
        <LinkForm key={url || example?.result.url || ''} initial={url || example?.result.url || ''} busy={live.isFetching} onCheck={check} />
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-muted">Saved examples</span>
          {examples.data?.map((e) => (
            <button
              key={e.name}
              type="button"
              aria-pressed={!url && e.name === exampleName}
              className={`rounded-sm border px-2 py-1 text-small hover:bg-surface-hover ${!url && e.name === exampleName ? 'border-action text-action' : 'border-line text-body'}`}
              onClick={() => setParams({ example: e.name })}
            >
              {e.name}
            </button>
          ))}
          {examples.error && <span className="text-error-600">Could not load them: {examples.error.message}</span>}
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
          <StateMessage>Paste a link above, or open a saved example.</StateMessage>
        )}
      </div>
    </div>
  )
}

/** Only web addresses become links, because these come from other sites and from the AI. */
function SafeLink({ url }: { url: string }) {
  if (!/^https?:\/\//i.test(url)) return null
  return <a href={url} target="_blank" rel="noreferrer noopener" className="block break-all text-small text-action hover:underline">{url}</a>
}

function LinkForm({ initial, busy, onCheck }: { initial: string; busy: boolean; onCheck: (link: string) => void }) {
  const [link, setLink] = useState(initial)
  return (
    <form
      className="flex flex-wrap gap-2"
      onSubmit={(e) => {
        e.preventDefault()
        const typed = link.trim()
        if (typed) onCheck(/^[a-z][a-z0-9+.-]*:\/\//i.test(typed) ? typed : `https://${typed}`)
      }}
    >
      <input
        value={link}
        maxLength={2000}
        inputMode="url"
        aria-label="Link to the source"
        placeholder="https://example.com/people"
        onChange={(e) => setLink(e.target.value)}
        className="min-w-0 flex-1 basis-60 rounded-sm border border-line bg-surface px-3 py-2 text-body outline-none focus:border-focus"
      />
      <button type="submit" className={PRIMARY} disabled={busy || !link.trim()}>
        {busy ? 'Checking…' : 'Check source'}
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
  const next = useMutation({
    mutationFn: () => api.sample(example ? { example } : { url: result.url }).then((sample) => ({ sample }), (e: Error) => ({ sampleProblem: e.message })),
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
  const canContinue = result.result === 'easy' || result.result === 'medium'

  return (
    <>
      <Panel className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-4">
        <span className={`rounded-sm px-3 py-1 text-h3 font-medium text-neutral-800 ${verdict.className}`}>{result.kind === 'file' && result.result === 'easy' ? 'Can download' : verdict.label}</span>
        {result.already_collected && <Tag>Already in Draup</Tag>}
        {result.needs_approval && <span className="rounded-sm bg-warning-100 px-3 py-1 text-h3 font-medium text-neutral-800">Needs approval</span>}
        <div className="min-w-60 flex-1">
          {result.who && <p className="font-medium text-ink">{result.who}</p>}
          <p className="text-body">{result.reason}</p>
          {result.similar_to && <p className="text-muted">Similar to {result.similar_to}, which Draup already collects.</p>}
        </div>
        {invented ? <Tag>Invented example</Tag> : <Tag>{saved ? 'Saved result, ' : 'Checked '}{date}</Tag>}
      </Panel>

      {result.route && (
        <section>
          <SectionTitle>Best way to get it</SectionTitle>
          <Panel className="space-y-2 px-4 py-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-h3 font-medium text-ink-strong">{result.route.title}</span>
              <Tag>{result.route.owner}</Tag>
            </div>
            <ol className="list-decimal space-y-1 pl-5 text-body">
              {result.route.steps.map((step) => <li key={step} className="break-words">{step}</li>)}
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
                <li key={a.url} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-divider px-4 py-3 first:border-t-0">
                  <div className="min-w-60 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium text-ink">{a.name}</span>
                      <Tag>{KINDS[a.kind]}</Tag>
                      {a.already_collected && <Tag>Already in Draup</Tag>}
                    </div>
                    <p className="text-body">{a.why}</p>
                    <SafeLink url={a.url} />
                    <p className="text-small text-muted">{a.opens ? 'We opened this link. ' : 'We could not confirm this link. '}Check its terms before using it.</p>
                  </div>
                  <button type="button" className={SECONDARY} onClick={() => onCheck(a.url)}>Check this</button>
                </li>
              ))}
            </ul>
          </Panel>
          <p className="mt-1 text-small text-muted">Suggested by AI. A person should confirm before we rely on it.</p>
        </section>
      )}

      {(result.fields.length > 0 || result.people.length > 0) && (
        <section>
          <SectionTitle>What we would get</SectionTitle>
          <Panel>
            {result.people.length > 0 && (
              <div className="overflow-x-auto border-b border-divider">
                <table className="w-full text-left text-general">
                  <thead className="text-muted">
                    <tr>{['Name', 'Job title', 'Company', 'Location'].map((h) => <th key={h} className="px-4 py-2 font-medium">{h}</th>)}</tr>
                  </thead>
                  <tbody>
                    {result.people.map((p, i) => (
                      <tr key={i} className="border-t border-divider align-top text-body">
                        {[p.name, p.title, p.company, p.location].map((v, j) => <td key={j} className="px-4 py-2">{v || <span className="text-muted">Not shown</span>}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <ul className="flex flex-wrap gap-2 px-4 py-3">
              {result.fields.map((f) => (
                <li key={f.label} title={f.example ?? undefined} className="inline-flex items-center gap-1 rounded-sm border border-line px-2 py-1 text-small text-body">
                  <CircleCheck size={14} className="text-success-600" /> {f.label}
                </li>
              ))}
            </ul>
          </Panel>
          {result.read_by === 'ai' && !invented && <p className="mt-1 text-small text-muted">Read by AI. Every value shown was found on the pages we opened.</p>}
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
                <li key={c.name} className="grid grid-cols-[20px_minmax(0,1fr)] gap-x-3 border-t border-divider px-4 py-3 first:border-t-0 sm:grid-cols-[20px_220px_minmax(0,1fr)]">
                  <Icon size={18} role="img" aria-label={label} className={`mt-0.5 ${className}`} />
                  <span className="font-medium text-ink">{c.name}</span>
                  <span className="col-start-2 break-words text-body sm:col-start-3">{c.detail}</span>
                </li>
              )
            })}
          </ul>
        </Panel>
      </section>

      <Panel className="flex flex-wrap items-center gap-3 px-4 py-3">
        {canContinue && result.needs_approval ? (
          <label className="flex flex-1 basis-60 items-center gap-2 text-body">
            <input type="checkbox" checked={approved} onChange={(e) => setApproved(e.target.checked)} />
            Someone has approved collecting this file
          </label>
        ) : (
          <p className="flex-1 basis-60 text-muted">
            {result.already_collected
              ? 'Draup already has this source. Continue only if you want to check its columns.'
              : canContinue
              ? 'Next, we take a sample from this source and see where each column goes.'
              : result.result === 'blocked'
                ? 'Try one of the other ways above, or ask the site for written permission.'
                : result.result === 'wrong_page'
                  ? 'Find the page that lists people and check that link.'
                  : 'This does not mean the source is blocked.'}
          </p>
        )}
        {!invented && (
          <button type="button" className={result.result === 'unknown' ? PRIMARY : SECONDARY} onClick={onRecheck}>
            {saved ? 'Check it live' : result.result === 'unknown' ? 'Try again' : 'Check again'}
          </button>
        )}
        {canContinue &&
          (result.needs_approval && !approved ? (
            <button type="button" className={PRIMARY} disabled>Continue to column mapping</button>
          ) : (
            <button type="button" className={PRIMARY} disabled={next.isPending} onClick={() => next.mutate()}>
              {next.isPending ? 'Getting a sample…' : 'Continue to column mapping'}
            </button>
          ))}
      </Panel>
    </>
  )
}
