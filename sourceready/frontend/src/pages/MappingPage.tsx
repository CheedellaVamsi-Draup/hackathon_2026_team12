import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowRight, ArrowRightLeft, Check, CheckCheck, ChevronDown, CircleHelp, Code2, Copy, KeyRound, MinusCircle, Pencil, Sparkles, TriangleAlert, Upload, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { INPUT, PRIMARY, SECONDARY, SMALL } from '../components/buttons'
import { KeyMetrics, LoadingState, NextBar, PageHeader, Panel, SectionTitle, StateMessage } from '../components/ui'
import { api } from '../lib/api'
import { useJourney } from '../lib/journey'
import type { ColumnMapping, MappingResult, Target } from '../lib/types'

const CELL = 'px-5 py-4 align-top'
const PILL = 'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-small font-semibold whitespace-nowrap'
const CONFIDENCE = {
  high: { label: 'High', className: 'border-success-100 bg-success-50 text-success-600', dot: 'bg-success-500' },
  medium: { label: 'Medium', className: 'border-warning-100 bg-warning-50 text-warning-600', dot: 'bg-warning-500' },
  none: { label: 'Not sure', className: 'border-error-100 bg-error-50 text-error-600', dot: 'bg-error-500' },
}

/** Uses the sample the last step took. Adding a file is only for sources we can't sample. */
export default function MappingPage() {
  const input = useRef<HTMLInputElement>(null)
  const { journey, start, update } = useJourney()
  const targets = useQuery({ queryKey: ['mapping-targets'], queryFn: api.mappingTargets })
  const sample = journey?.sample
  const map = useQuery({
    queryKey: ['mapping', journey?.name, sample?.csv.length, sample?.csv.slice(0, 2000)],
    queryFn: () => api.mapText(sample!.csv, journey!.name),
    enabled: !!sample && !journey?.mapping,
    staleTime: Infinity,
    gcTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
  })
  useEffect(() => {
    if (map.data && sample && !journey?.mapping) update({ mapping: map.data })
  }, [map.data, sample, journey?.mapping, update])

  const addFile = useMutation({
    mutationFn: async (file: File) => {
      const csv = await file.text()
      const rows = csv.trimEnd().split('\n').length - 1
      return { name: file.name.replace(/\.[^.]+$/, ''), sample: { csv, rows, note: `${rows.toLocaleString('en-US')} rows from ${file.name}`, invented: false } }
    },
    onSuccess: ({ name, sample: added }) => {
      // A file for the source being looked at stays with it. Otherwise it starts a new one.
      if (journey && !journey.sample) start({ ...journey, sample: added, sampleProblem: undefined })
      else start({ name, sample: added })
    },
  })
  const example = useMutation({
    mutationFn: async () => {
      const [taken, saved] = await Promise.all([api.sample({ example: 'Texas licences' }), api.harvestabilityExamples()])
      return { taken, harvest: saved.find((e) => e.name === 'Texas licences')?.result }
    },
    onSuccess: ({ taken, harvest }) => start({ name: 'Texas licences', example: 'Texas licences', place: 'Texas', url: harvest?.url, harvest, sample: taken }),
  })
  const error = map.error ?? addFile.error ?? example.error

  return (
    <div className="space-y-8">
      <PageHeader
        step={3}
        title="Where does each column go?"
        actions={<>
          {!journey && (
            <button type="button" className={SECONDARY} disabled={example.isPending} onClick={() => example.mutate()}>
              <Sparkles size={15} aria-hidden /> Try the Texas example
            </button>
          )}
          <button type="button" className={SECONDARY} disabled={map.isFetching} onClick={() => input.current?.click()}>
            <Upload size={16} /> {sample ? 'Use another file' : 'Add a CSV file'}
          </button>
          <input
            ref={input}
            type="file"
            accept=".csv,.tsv,.txt"
            aria-label="Source file"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) addFile.mutate(file)
              e.target.value = ''
            }}
          />
        </>}
      >
        We use the sample from your source. Check the suggestions and approve them.
      </PageHeader>

      {map.isFetching && <LoadingState title="Working out where each column goes" detail={sample?.note} expected="15 to 60 seconds with AI" slowAfter={90} />}
      {error && !map.isFetching && <StateMessage tone="error">Could not read this source: {error.message}</StateMessage>}
      {targets.error && <StateMessage tone="error">Could not load our column list: {targets.error.message}</StateMessage>}
      {!sample && (
        <StateMessage>
          {journey?.sampleProblem
            ? `${journey.sampleProblem} Add its file once as a CSV, and the next steps will use it too.`
            : 'Check a source in Harvestability first, and its data comes here by itself. Or add a CSV file.'}
        </StateMessage>
      )}
      {journey?.mapping && targets.data && (
        <Review key={`${journey.name} ${sample?.csv.length}`} source={{ name: journey.name, result: journey.mapping }} targets={targets.data} />
      )}
    </div>
  )
}

type Source = { name: string; result: MappingResult }
type Choice = { targets: string[]; decided: boolean; editing: boolean }

function Review({ source, targets }: { source: Source; targets: Target[] }) {
  const { result } = source
  const { journey, update: updateJourney } = useJourney()
  const navigate = useNavigate()
  // What was approved before, when coming back to this step.
  const before = journey?.columns
  const [name, setName] = useState(source.name)
  const [choices, setChoices] = useState<Record<string, Choice>>(() =>
    Object.fromEntries(
      result.columns.map((c) => [
        c.source_column,
        before
          ? { targets: before[c.source_column] ?? [], decided: true, editing: false }
          : { targets: c.targets, decided: c.decision === 'skip', editing: c.decision === 'review' },
      ]),
    ),
  )
  const [showSkipped, setShowSkipped] = useState(false)
  const [copied, setCopied] = useState('')
  const approve = useMutation({
    mutationFn: api.approveMapping,
    onSuccess: () =>
      updateJourney({
        columns: Object.fromEntries(result.columns.filter((c) => choices[c.source_column].targets.length).map((c) => [c.source_column, choices[c.source_column].targets])),
        missing: missing.map((t) => t.label),
        value: undefined,
      }),
  })

  const update = (column: string, change: Partial<Choice>) => {
    approve.reset()
    setCopied('')
    setChoices((all) => ({ ...all, [column]: { ...all[column], ...change } }))
  }

  const order = { review: 0, medium: 1, high: 2 }
  const rank = (c: ColumnMapping) =>
    c.decision === 'review' ? order.review : c.confidence === 'high' ? order.high : order.medium
  const toDecide = result.columns.filter((c) => c.decision !== 'skip').sort((a, b) => rank(a) - rank(b))
  const skipped = result.columns.filter((c) => c.decision === 'skip')

  const all = result.columns.map((c) => choices[c.source_column])
  const left = all.filter((c) => !c.decided).length
  const core = targets.filter((t) => t.core)
  const used = new Set(all.flatMap((c) => c.targets))
  const missing = core.filter((t) => !used.has(t.id))

  const submit = () =>
    approve.mutate({
      source_name: name.trim(),
      source_type: result.source_type,
      rows_checked: result.rows_checked,
      warnings: result.warnings,
      columns: result.columns.map((c) => {
        const chosen = choices[c.source_column].targets
        const asSuggested = chosen.join() === c.targets.join()
        return {
          source_column: c.source_column,
          targets: chosen,
          how: asSuggested ? c.how : '',
          warnings: asSuggested ? c.warnings : [],
        }
      }),
    })

  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied('Copied')
    } catch {
      setCopied('Could not copy. Select the text instead.')
    }
  }

  const rows = (columns: ColumnMapping[]) =>
    columns.map((c) => (
      <Row key={c.source_column} column={c} choice={choices[c.source_column]} targets={targets} onChange={(change) => update(c.source_column, change)} />
    ))

  return (
    <>
      <Panel className="flex flex-wrap items-center gap-3 bg-linear-to-r from-information-50 to-surface px-5 py-3.5">
        <span className={`${PILL} ${result.method === 'ai' ? 'border-secondary-100 bg-secondary-50 text-secondary-600' : 'border-information-100 bg-surface text-information-600'}`}>
          {result.method === 'ai' ? <Sparkles size={12} aria-hidden /> : <Code2 size={12} aria-hidden />} {result.method === 'ai' ? 'AI' : 'Rules'}
        </span>
        <p className="flex-1 basis-60 text-body">{result.method_note}</p>
      </Panel>

      <KeyMetrics
        title={`${result.columns.length} columns, ${result.rows_checked.toLocaleString()} rows checked`}
        metrics={[
          { label: 'Mapped', value: String(all.filter((c) => c.targets.length).length), icon: ArrowRightLeft, tone: 'green' },
          { label: 'Not needed', value: String(all.filter((c) => c.decided && !c.targets.length).length), icon: MinusCircle, tone: 'indigo' },
          { label: 'Left to decide', value: String(left), icon: CircleHelp, tone: 'orange' },
          { label: 'Key columns found', value: `${core.length - missing.length} of ${core.length}`, icon: KeyRound, tone: missing.length ? 'red' : 'yellow' },
        ]}
      />

      {(result.warnings.length > 0 || missing.length > 0) && (
        <section>
          <SectionTitle>Check before loading</SectionTitle>
          <Panel className="space-y-2 border-warning-100 bg-warning-50 px-5 py-4">
            {[...(missing.length ? [`This source has no ${missing.map((t) => t.label.toLowerCase()).join(' or ')}.`] : []), ...result.warnings].map((w) => (
              <p key={w} className="flex gap-2 text-body">
                <TriangleAlert size={16} className="mt-1 shrink-0 text-warning-600" /> {w}
              </p>
            ))}
          </Panel>
        </section>
      )}

      <section>
        <SectionTitle>Columns to decide</SectionTitle>
        <Panel className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-left">
            <thead className="bg-table-head">
              <tr>
                {['Source column', 'Goes to', 'Confidence', 'What to know', 'Decision'].map((h) => (
                  <th key={h} className="h-11 px-5 text-small font-semibold tracking-wide whitespace-nowrap text-muted uppercase">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows(toDecide)}
              {skipped.length > 0 && (
                <tr className="border-t border-divider">
                  <td colSpan={5} className="px-5 py-3">
                    <button type="button" aria-expanded={showSkipped} className="inline-flex items-center gap-1.5 font-semibold text-action hover:text-action-hover" onClick={() => setShowSkipped((s) => !s)}>
                      <ChevronDown size={16} className={`transition ${showSkipped ? 'rotate-180' : ''}`} aria-hidden />
                      {showSkipped ? 'Hide' : 'Show'} {skipped.length} columns we don't need
                    </button>
                  </td>
                </tr>
              )}
              {showSkipped && rows(skipped)}
            </tbody>
          </table>
        </Panel>
      </section>

      {result.draft_code && (
        <details className="group rounded-lg border border-line/80 bg-surface px-5 py-4 shadow-low">
          <summary className="flex cursor-pointer items-center gap-2 font-semibold text-action">
            <Code2 size={16} aria-hidden /> Draft code for engineers
            <ChevronDown size={16} className="ml-auto transition group-open:rotate-180" aria-hidden />
          </summary>
          <p className="mt-3 text-muted">This is the AI's first suggestion. It doesn't include your changes.</p>
          <pre className="mt-2 overflow-x-auto rounded-md bg-neutral-50 p-4 text-small text-body">{result.draft_code}</pre>
        </details>
      )}

      <NextBar>
        <label className="flex min-w-0 flex-1 basis-72 items-center gap-3 text-small font-semibold text-ink">
          <span className="shrink-0">Source name</span>
          <input
            value={name}
            maxLength={120}
            onChange={(e) => {
              approve.reset()
              setName(e.target.value)
            }}
            className={`${INPUT} mt-0 max-w-md min-w-40 font-normal`}
          />
        </label>
        <button
          type="button"
          className={SECONDARY}
          disabled={!toDecide.some((c) => !choices[c.source_column].decided && choices[c.source_column].targets.length)}
          onClick={() =>
            setChoices((prev) =>
              Object.fromEntries(Object.entries(prev).map(([k, c]) => [k, c.targets.length ? { ...c, decided: true, editing: false } : c])),
            )
          }
        >
          <CheckCheck size={16} aria-hidden /> Approve all suggestions
        </button>
        <button type="button" className={PRIMARY} disabled={left > 0 || !name.trim() || approve.isPending} onClick={submit}>
          {left > 0 ? `${left} left to decide` : approve.isPending ? 'Saving…' : <><Check size={16} aria-hidden /> Approve mapping</>}
        </button>
      </NextBar>

      {approve.error && <StateMessage tone="error">Could not save: {approve.error.message}</StateMessage>}
      {approve.data && (
        <section aria-live="polite" className="animate-rise">
          <SectionTitle>Mapping saved. Ticket text</SectionTitle>
          <Panel className="overflow-hidden">
            <div className="flex items-center gap-3 border-b border-success-100 bg-success-50 px-5 py-3 font-semibold text-success-600">
              <span className="flex size-7 items-center justify-center rounded-full bg-surface"><Check size={15} strokeWidth={3} aria-hidden /></span>
              Saved. Share this with the engineers who will load it.
            </div>
            <pre className="px-5 py-4 font-sans text-general whitespace-pre-wrap text-body">{approve.data.ticket_text}</pre>
            <div className="flex flex-wrap items-center gap-3 border-t border-divider bg-linear-to-r from-primary-50 to-secondary-50 px-5 py-4">
              <button type="button" className={SECONDARY} onClick={() => copy(approve.data.ticket_text)}><Copy size={14} aria-hidden /> Copy ticket text</button>
              <span className="text-muted" role="status">{copied}</span>
              <button type="button" className={`${PRIMARY} ml-auto`} onClick={() => navigate('/value')}>Continue to value addition <ArrowRight size={16} aria-hidden /></button>
            </div>
          </Panel>
        </section>
      )}
    </>
  )
}

function Row({ column, choice, targets, onChange }: {
  column: ColumnMapping
  choice: Choice
  targets: Target[]
  onChange: (change: Partial<Choice>) => void
}) {
  const label = (id: string) => targets.find((t) => t.id === id)?.label ?? id
  const suggested = column.targets.join()
  const notNeeded = choice.decided && choice.targets.length === 0
  const changed = choice.targets.join() !== suggested
  const confidence = CONFIDENCE[column.confidence]
  // The suggestion's advice only holds for the suggestion.
  const notes = changed || column.targets.length === 0 ? [column.reason] : [...column.warnings, column.how]

  return (
    <tr className={`border-t border-divider transition hover:bg-surface-hover ${choice.decided ? '' : 'bg-primary-50/30'}`}>
      <td className={CELL}>
        <div className="font-semibold text-ink">{column.source_column}</div>
        <div className="max-w-56 truncate text-small text-muted">
          {column.examples[0] ?? 'Empty'} · {column.fill_pct}% filled
        </div>
      </td>
      <td className={`${CELL} text-ink`}>
        {choice.editing ? (
          <select
            aria-label={`Where ${column.source_column} goes`}
            value={choice.targets.join()}
            className="h-9 w-48 rounded-md border border-line bg-surface px-2.5 text-general text-body shadow-low outline-none focus:border-focus focus:ring-4 focus:ring-primary-100"
            onChange={(e) => onChange({ targets: e.target.value ? e.target.value.split(',') : [], decided: false })}
          >
            <option value="">Choose a column</option>
            {column.targets.length > 1 && <option value={suggested}>{column.targets.map(label).join(' and ')}</option>}
            {targets.map((t) => (
              <option key={t.id} value={t.id}>{t.label}</option>
            ))}
          </select>
        ) : notNeeded ? (
          <span className="text-muted">Not needed</span>
        ) : (
          <span className="flex flex-col items-start gap-1.5">
            {choice.targets.map((t) => <span key={t} className="rounded-md bg-primary-50 px-2 py-0.5 font-medium whitespace-nowrap text-primary-700">{label(t)}</span>)}
          </span>
        )}
      </td>
      <td className={CELL}>
        {changed ? (
          <span className={`${PILL} border-primary-100 bg-primary-50 text-action`}><Pencil size={11} aria-hidden /> Your choice</span>
        ) : (
          <span className={`${PILL} ${confidence.className}`}><span className={`size-1.5 rounded-full ${confidence.dot}`} aria-hidden /> {confidence.label}</span>
        )}
      </td>
      <td className={`${CELL} min-w-56 text-general text-body`}>
        <div className="space-y-1">{notes.filter(Boolean).map((n) => <p key={n}>{n}</p>)}</div>
      </td>
      <td className={`${CELL} w-52`}>
        {choice.decided ? (
          <span className="flex flex-wrap items-center gap-2">
            {!notNeeded && <span className={`${PILL} border-success-100 bg-success-50 text-success-600`}><Check size={12} strokeWidth={3} aria-hidden /> Approved</span>}
            <button type="button" className={SMALL} onClick={() => onChange({ decided: false, editing: true })}>
              {notNeeded ? 'Use it' : 'Change'}
            </button>
          </span>
        ) : (
          <span className="flex flex-wrap gap-1.5">
            {choice.targets.length > 0 && (
              <button type="button" className={`${SMALL} border-success-100 bg-success-50 text-success-600 hover:border-success-500 hover:bg-success-50 hover:text-success-600`} onClick={() => onChange({ decided: true, editing: false })}><Check size={12} strokeWidth={3} aria-hidden /> Approve</button>
            )}
            <button type="button" className={SMALL} onClick={() => onChange({ targets: [], decided: true, editing: false })}><X size={12} aria-hidden /> Not needed</button>
            {!choice.editing && (
              <button type="button" className={SMALL} onClick={() => onChange({ editing: true })}><Pencil size={11} aria-hidden /> Change</button>
            )}
          </span>
        )}
      </td>
    </tr>
  )
}
