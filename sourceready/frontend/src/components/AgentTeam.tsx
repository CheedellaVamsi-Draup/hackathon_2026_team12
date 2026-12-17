import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Bot, Check, ChevronDown, ExternalLink, FileSearch, Handshake, LoaderCircle, Search, ShieldCheck, Bookmark, TriangleAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { useJourney } from '../lib/journey'
import type { AgentResult, AgentRun, AgentSource } from '../lib/types'
import { PRIMARY, SMALL, chip } from './buttons'
import { KeyMetrics, LoadingState, Panel, SectionTitle, StateMessage, Tag } from './ui'

// Step 1 of Find a source (on the Source tab): the agent team finds and vets sources for the chosen
// family. Scouts search, the analyst opens each source, the team lead decides, the harvester checks it
// can be collected. Used only on the Find a source page.

const PILL = 'inline-flex items-center gap-1.5 rounded-sm border px-1.5 py-0.5 text-small font-semibold whitespace-nowrap'
const DECISION: Record<string, { label: string; className: string }> = {
  shortlist: { label: 'Shortlisted', className: 'border-success-100 bg-success-50 text-success-600' },
  hold: { label: 'On hold', className: 'border-warning-100 bg-warning-50 text-warning-600' },
  needs_info: { label: 'Needs info', className: 'border-information-100 bg-information-50 text-information-600' },
  reject: { label: 'Rejected', className: 'border-error-100 bg-error-50 text-error-600' },
  profiled: { label: 'Not decided', className: 'border-line bg-neutral-50 text-neutral-600' },
  found: { label: 'Found only', className: 'border-line bg-neutral-50 text-neutral-600' },
}
const STAGES = [
  { id: 'scouts', label: 'Four scouts search the web' },
  { id: 'analyst', label: 'Analyst opens each source' },
  { id: 'team lead', label: 'Team lead decides' },
  { id: 'harvester', label: 'Harvester checks collection' },
]
const TOP = new Set(['shortlist', 'hold', 'needs_info'])
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
/** "2026-12-17 17:00:37" -> "17 Dec 17:00"; "2026-12-17" -> "17 Dec". */
const when = (finished: string | null) => {
  const m = finished?.match(/^\d{4}-(\d{2})-(\d{2})(?:[ T](\d{2}:\d{2}))?/)
  return m ? `${Number(m[2])} ${MONTHS[Number(m[1]) - 1]}${m[3] ? ` ${m[3]}` : ''}` : 'Saved'
}

export default function AgentTeam({ country, family, run, onRun }: {
  country: string
  family: string
  /** '' (none yet), a live run's id, or saved:<key> for a saved run. */
  run: string
  onRun: (run: string) => void
}) {
  const examples = useQuery({ queryKey: ['agent-examples'], queryFn: api.agentExamples, staleTime: Infinity })
  const saved = examples.data?.filter((e) => e.country === country && e.family === family) ?? []
  const savedKey = run.startsWith('saved:') ? run.slice(6) : ''
  const start = useMutation({ mutationFn: () => api.agentStart(country, family), onSuccess: (r) => onRun(r.id) })
  const live = useQuery({
    queryKey: ['agent-run', run],
    queryFn: () => api.agentRun(run),
    enabled: run !== '' && !savedKey,
    // Stop asking once it ended, or once the server says it no longer has the run.
    refetchInterval: (q) => (q.state.error || (q.state.data && ['done', 'failed'].includes(q.state.data.stage)) ? false : 3000),
    retry: false,
  })
  const example = useQuery({ queryKey: ['agent-example', savedKey], queryFn: () => api.agentExample(savedKey), enabled: savedKey !== '', staleTime: Infinity })
  // A run the server no longer has (it restarted) isn't running, even though the last answer said so.
  const running = !!live.data && !live.error && !['done', 'failed'].includes(live.data.stage)
  const queryClient = useQueryClient()
  const latest = saved[0]?.key // the list is newest first
  // Every finished run is stored (backend app/agent_store/): a family that has one opens with its latest
  // results, so nothing is searched (or paid for) again unless "Run again" is pressed.
  useEffect(() => {
    if (run === '' && latest && !start.isPending) onRun(`saved:${latest}`)
  }, [run, latest, start.isPending, onRun])
  // A run that just finished is stored on the server: list it with the saved runs.
  const finished = live.data?.stage === 'done'
  useEffect(() => {
    if (finished) queryClient.invalidateQueries({ queryKey: ['agent-examples'] })
  }, [finished, queryClient])

  if (!country || !family) {
    return (
      <Panel className="p-5 sm:p-6">
        <SectionTitle>Find sources with the agent team</SectionTitle>
        <StateMessage>Choose a country and a job family first. The agent team searches for that family's sources.</StateMessage>
      </Panel>
    )
  }

  return (
    <Panel className="space-y-5 p-5 sm:p-6">
      <div>
        <SectionTitle>Find sources with the agent team</SectionTitle>
        <p className="-mt-1 max-w-3xl text-body text-muted">
          For <b className="text-ink">{family}</b> in <b className="text-ink">{country}</b>. Four AI scouts search the web in the local language, each from a different
          angle: government registers, industry bodies, local lists and worker platforms. An analyst opens every source, a lead picks the best, and a
          harvester checks that each can be collected. There is no search limit, so a run takes about 5 to 20 minutes. Every finished run is saved,
          so this family opens with its latest results next time.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className={PRIMARY} disabled={start.isPending || running} onClick={() => start.mutate()}>
          <Bot size={16} aria-hidden /> {running ? 'The team is working…' : start.isPending ? 'Starting…' : savedKey || finished ? 'Run again' : 'Run Agent'}
        </button>
      </div>
      {saved.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="mr-1 inline-flex items-center gap-1.5 text-small font-semibold text-muted"><Bookmark size={14} aria-hidden /> Saved runs</span>
          {saved.map((e) => (
            <button key={e.key} type="button" disabled={running} aria-pressed={run === `saved:${e.key}`} className={chip(run === `saved:${e.key}`)} onClick={() => onRun(`saved:${e.key}`)}>
              {when(e.finished)} · {e.deep ? 'deep dive' : 'one scout'} · {e.counts.shortlisted ?? 0} shortlisted
            </button>
          ))}
        </div>
      )}

      {start.error && <StateMessage tone="error">Could not start the team: {start.error.message}</StateMessage>}
      {savedKey ? (
        example.isPending ? <p className="text-muted">Opening the saved run…</p>
          : example.error ? <StateMessage tone="error">{example.error.message}</StateMessage>
            : <Result result={example.data} />
      ) : run === '' ? null : live.error ? (
        <StateMessage tone="error">{live.error.message}</StateMessage>
      ) : live.data?.stage === 'failed' ? (
        <StateMessage tone="error">The run stopped: {live.data.error}</StateMessage>
      ) : live.data?.result ? (
        <Result result={live.data.result} />
      ) : live.data ? (
        <Progress run={live.data} />
      ) : (
        <p className="text-muted">Checking the run…</p>
      )}
    </Panel>
  )
}

function Progress({ run }: { run: AgentRun }) {
  const at = STAGES.findIndex((s) => s.id === run.stage)
  return (
    <LoadingState
      title="The agent team is at work"
      expected="5 to 20 minutes"
      slowAfter={1500}
      detail={
        <div className="space-y-3">
          <ol className="flex flex-wrap justify-center gap-x-5 gap-y-1.5 text-small">
            {STAGES.map((s, i) => (
              <li key={s.id} className={`inline-flex items-center gap-1.5 ${i === at ? 'font-semibold text-action' : i < at ? 'text-success-600' : 'text-muted'}`}>
                {i < at ? <Check size={13} strokeWidth={3} aria-hidden /> : i === at ? <LoaderCircle size={13} className="animate-spin" aria-hidden /> : <span className="size-1.5 rounded-full bg-neutral-300" aria-hidden />}
                {s.label}
              </li>
            ))}
          </ol>
          <p className="text-small text-muted">
            {run.candidates != null && `${run.candidates} candidate${run.candidates === 1 ? '' : 's'} · `}
            {/* Searches and pages count up as the agents start them. No cost while sourcing: it shows when the run ends. */}
            {run.cost.searches + run.cost.fetches === 0 ? 'Starting the first searches…' : `${run.cost.searches} searches, ${run.cost.fetches} pages opened`}
          </p>
        </div>
      }
    />
  )
}

function Result({ result }: { result: AgentResult }) {
  const [rest, setRest] = useState(false)
  const top = result.sources.filter((s) => TOP.has(s.decision))
  const others = result.sources.filter((s) => !TOP.has(s.decision))
  const c = result.counts
  return (
    <div className="animate-rise space-y-5">
      <p className="text-small text-muted">
        {result.saved ? `Saved run · ${when(result.finished)}` : `Run finished ${result.finished ?? ''}`}
        {result.deep && ' · deep dive'}
        {result.cost_usd != null && ` · cost $${result.cost_usd.toFixed(2)}`}
      </p>
      {(result.problems ?? []).map((p) => (
        // An agent that gave no usable answer: the run went on without it, and says so.
        <p key={p} className="flex gap-2 rounded-md border border-warning-100 bg-warning-50 px-3 py-2 text-body">
          <TriangleAlert size={16} className="mt-1 shrink-0 text-warning-600" aria-hidden /> {p}
        </p>
      ))}
      <KeyMetrics
        title="What the team found"
        metrics={[
          { label: 'Candidates looked at', value: String((c.candidates ?? 0) + (c.rejected_on_sight ?? 0)), icon: Search, tone: 'indigo' },
          { label: 'Profiled by the analyst', value: String(c.profiled ?? 0), icon: FileSearch, tone: 'yellow' },
          { label: 'Shortlisted', value: String(c.shortlisted ?? 0), icon: Check, tone: 'green' },
          { label: 'Harvestable', value: String(c.harvestable ?? 0), icon: ShieldCheck, tone: 'orange' },
        ]}
      />
      {result.recommendation && (
        <Panel className="border-primary-200 bg-primary-50/40 p-4">
          <h3 className="mb-1 text-small font-semibold text-muted">The team lead recommends</h3>
          <p className="text-body">{result.recommendation}</p>
        </Panel>
      )}
      <section className="space-y-3">
        <h3 className="text-general font-semibold text-ink">{top.length ? 'Sources to look at' : 'No source was shortlisted or put on hold'}</h3>
        {top.map((s) => <SourceCard key={s.id} source={s} country={result.country} family={result.family} />)}
        {others.length > 0 && (
          <button type="button" className={SMALL} onClick={() => setRest((r) => !r)}>
            <ChevronDown size={12} className={rest ? 'rotate-180' : ''} aria-hidden /> {rest ? 'Hide' : 'Show'} {others.length} rejected or undecided
          </button>
        )}
        {rest && others.map((s) => <SourceCard key={s.id} source={s} country={result.country} family={result.family} />)}
      </section>
      {result.partners.length > 0 && (
        <section>
          <h3 className="mb-2 inline-flex items-center gap-1.5 text-general font-semibold text-ink"><Handshake size={16} className="text-action" aria-hidden /> Partnership targets</h3>
          <ul className="space-y-2">
            {result.partners.map((p) => (
              <li key={p.name} className="rounded-md border border-line/80 bg-surface px-4 py-3 text-body shadow-low">
                <b className="text-ink">{p.name}</b>{p.people && Number(p.people) !== 0 && <span className="text-muted"> · {Number(p.people) ? Number(p.people).toLocaleString('en-US') : p.people} people</span>}
                {p.why && <p className="text-small text-muted">{p.why}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}
      {result.searches.length > 0 && (
        <details className="group rounded-lg border border-line/80 bg-surface px-5 py-3 shadow-low">
          <summary className="flex cursor-pointer items-center gap-2 text-small font-semibold text-action">
            What the scouts searched ({result.searches.length}) <ChevronDown size={14} className="ml-auto transition group-open:rotate-180" aria-hidden />
          </summary>
          <ul className="mt-2 list-disc space-y-0.5 pl-5 text-small text-body">{result.searches.map((q) => <li key={q}>{q}</li>)}</ul>
        </details>
      )}
    </div>
  )
}

function SourceCard({ source: s, country, family }: { source: AgentSource; country: string; family: string }) {
  const { start } = useJourney()
  const navigate = useNavigate()
  const d = DECISION[s.decision] ?? DECISION.found
  const facts = [
    ['Access', s.access],
    ['People in scope', s.people_in_scope],
    ['New people (estimate)', s.new_people],
    ['Legal first read', s.legal],
  ].filter(([, v]) => v && v !== 'unknown') as [string, string][]
  return (
    <Panel className="space-y-3 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-60 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="font-semibold text-ink-strong">{s.name}</h4>
            <span className={`${PILL} ${d.className}`}>{d.label}{s.score != null && ` · ${s.score}/100`}</span>
            {s.harvest?.verdict && <Tag>{s.harvest.verdict}</Tag>}
          </div>
          <p className="text-small text-muted">{[s.publisher, s.source_type, s.region].filter(Boolean).join(' · ')}</p>
        </div>
        {s.url && /^https?:\/\//i.test(s.url) && (
          <button
            type="button"
            className={PRIMARY}
            onClick={() => {
              start({ name: s.name, url: s.url!, need: family, place: country })
              navigate(`/harvest?url=${encodeURIComponent(s.url!)}`)
            }}
          >
            Check this source <ArrowRight size={16} aria-hidden />
          </button>
        )}
      </div>
      {(s.rationale || s.gate_failed) && <p className="text-body">{s.gate_failed && <b>Failed: {s.gate_failed}. </b>}{s.rationale}</p>}
      {facts.length > 0 && (
        <dl className="grid gap-x-5 gap-y-1 text-small sm:grid-cols-2">
          {facts.map(([k, v]) => (
            <div key={k} className="flex gap-2"><dt className="shrink-0 font-semibold text-muted">{k}</dt><dd className="min-w-0 break-words text-body">{v}</dd></div>
          ))}
        </dl>
      )}
      {s.harvest?.download_url && /^https?:\/\//i.test(s.harvest.download_url) && (
        <p className="text-small text-body">
          Download: <a href={s.harvest.download_url} target="_blank" rel="noreferrer noopener" className="break-all text-action hover:underline">{s.harvest.download_url}</a>
          {s.harvest.effort && <span className="text-muted"> · effort {s.harvest.effort}</span>}
        </p>
      )}
      {s.url && /^https?:\/\//i.test(s.url) && (
        <a href={s.url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 text-small break-all text-action hover:underline">
          <ExternalLink size={12} className="shrink-0" aria-hidden /> {s.url}
        </a>
      )}
    </Panel>
  )
}
