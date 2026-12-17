import { useQuery } from '@tanstack/react-query'
import { Bot, CalendarDays, CircleCheck, CircleX, Clock, HardDrive, Hash, Minus, Timer, TriangleAlert, Users } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import Steps from '../components/Steps'
import { KeyMetrics, Panel, SectionTitle, StateMessage, Tag, type Metric } from '../components/ui'
import { api } from '../lib/api'
import type { HarvestResult } from '../lib/types'

const PRIMARY = 'rounded-sm bg-action px-4 py-2 text-general font-medium text-surface hover:bg-action-hover disabled:bg-surface-disabled disabled:text-disabled'
const SECONDARY = 'rounded-sm border border-line bg-surface px-4 py-2 text-general font-medium text-body hover:bg-surface-hover disabled:text-disabled'

const RESULTS = {
  easy: { label: 'Easy', className: 'bg-success-50' },
  medium: { label: 'Medium', className: 'bg-warning-100' },
  blocked: { label: 'Blocked', className: 'bg-error-100' },
  unknown: { label: 'Could not check', className: 'bg-neutral-100' },
}
const STATUSES = {
  pass: { label: 'Pass', icon: CircleCheck, className: 'text-success-600' },
  warn: { label: 'Warning', icon: TriangleAlert, className: 'text-warning-600' },
  fail: { label: 'Fail', icon: CircleX, className: 'text-error-600' },
  not_checked: { label: 'Not checked', icon: Minus, className: 'text-muted' },
}
const FACTS: Record<string, Pick<Metric, 'icon' | 'tone'>> = {
  Size: { icon: HardDrive, tone: 'indigo' },
  People: { icon: Users, tone: 'indigo' },
  'Time per page': { icon: Timer, tone: 'yellow' },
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
        <p className="text-muted">Paste a link to a file or a page that lists people.</p>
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
          <StateMessage>Checking the site. This can take up to a minute…</StateMessage>
        ) : url && live.error ? (
          <StateMessage tone="error">{live.error.message}</StateMessage>
        ) : shown ? (
          <Result
            key={`${shown.url} ${shown.checked_at}`}
            result={shown}
            saved={!url}
            invented={!url && !!example?.invented}
            onRecheck={() => check(shown.url)}
          />
        ) : (
          <StateMessage>Paste a link above, or open a saved example.</StateMessage>
        )}
      </div>
    </div>
  )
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

function Result({ result, saved, invented, onRecheck }: {
  result: HarvestResult
  saved: boolean
  invented: boolean
  onRecheck: () => void
}) {
  const [approved, setApproved] = useState(false)
  const verdict = RESULTS[result.result]
  const date = new Date(result.checked_at).toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
  const canContinue = result.result === 'easy' || result.result === 'medium'

  return (
    <>
      <Panel className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-4">
        <span className={`rounded-sm px-3 py-1 text-h3 font-medium text-neutral-800 ${verdict.className}`}>{result.already_collected ? 'Can harvest' : verdict.label}</span>
        {result.already_collected && <Tag>Already in Draup</Tag>}
        {result.needs_approval && <span className="rounded-sm bg-warning-100 px-3 py-1 text-h3 font-medium text-neutral-800">Needs approval</span>}
        <p className="min-w-60 flex-1 text-body">{result.reason}</p>
        {invented ? <Tag>Invented example</Tag> : <Tag>{saved ? 'Saved result, ' : 'Checked '}{date}</Tag>}
      </Panel>

      {result.facts.length > 0 && (
        <KeyMetrics
          title={result.already_collected ? 'How Draup gets it today' : 'Size and effort'}
          metrics={result.facts.map((f) => ({ ...f, ...(FACTS[f.label] ?? { icon: Hash, tone: 'indigo' }) }))}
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
              ? 'Next, upload a sample to see where each column goes.'
              : result.result === 'blocked'
                ? "Don't collect this source unless the site gives written permission."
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
            <Link to="/mapping" className={PRIMARY}>Continue to column mapping</Link>
          ))}
      </Panel>
    </>
  )
}
