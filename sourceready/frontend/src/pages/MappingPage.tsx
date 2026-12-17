import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, ArrowRightLeft, Check, CheckCheck, ChevronDown, CircleHelp, Copy, FileText, Pencil, Plus, RefreshCw, SearchX, Sparkles, Trash2, TriangleAlert, Upload, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { INPUT, PRIMARY, SECONDARY, SMALL } from '../components/buttons'
import { KeyMetrics, LoadingState, NextBar, PageHeader, Panel, SectionTitle, StateMessage } from '../components/ui'
import { api } from '../lib/api'
import { useJourney } from '../lib/journey'
import type { ColumnMapping, MappingResult, NewColumn, Target } from '../lib/types'

const CELL = 'px-5 py-4 align-top'
const PILL = 'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-small font-semibold whitespace-nowrap'
const CONFIDENCE = {
  high: { label: 'High', className: 'border-success-100 bg-success-50 text-success-600', dot: 'bg-success-500' },
  medium: { label: 'Medium', className: 'border-warning-100 bg-warning-50 text-warning-600', dot: 'bg-warning-500' },
  none: { label: 'Not sure', className: 'border-error-100 bg-error-50 text-error-600', dot: 'bg-error-500' },
}
const DETAILS = 'group rounded-lg border border-line/80 bg-surface px-5 py-4 shadow-low'
const SUMMARY = 'flex cursor-pointer items-center gap-2 font-semibold text-action'

const plural = (n: number, word: string) => `${n.toLocaleString('en-US')} ${word}${n === 1 ? '' : 's'}`

/** Records in a CSV, not lines: a quoted value can span several lines. */
function countRecords(csv: string): number {
  let lines = 0
  let quoted = false
  for (const ch of csv.trimEnd()) {
    if (ch === '"') quoted = !quoted
    else if (ch === '\n' && !quoted) lines++
  }
  return lines // the header line is not counted: it ends with the first newline
}

/** Uses the sample the last step took. Adding a file is only for sources we can't sample. */
export default function MappingPage() {
  const input = useRef<HTMLInputElement>(null)
  const { journey, start, update, clear } = useJourney()
  const queryClient = useQueryClient()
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
      const rows = countRecords(csv)
      return { name: file.name.replace(/\.[^.]+$/, ''), sample: { csv, rows, columns: [], note: `${plural(rows, 'row')} from ${file.name}`, invented: false } }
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

  // Drops the file and everything worked out from it, so the next file replaces it.
  const removeSample = () => {
    addFile.reset()
    // Forget the answer too: adding the same file again asks the mapper afresh.
    queryClient.removeQueries({ queryKey: ['mapping'] })
    const found = journey && (journey.harvest || journey.url || journey.example || journey.need)
    // A source that only came from a file was named after it, so it goes too.
    if (found) update({ sample: undefined, sampleProblem: undefined, mapping: undefined, columns: undefined, missing: undefined })
    else clear()
  }

  // Maps the same file again, with today's mapper: a saved result doesn't change by itself.
  const mapAgain = () => {
    queryClient.removeQueries({ queryKey: ['mapping'] })
    update({ mapping: undefined, columns: undefined, missing: undefined })
  }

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
          {!sample && (
            <button type="button" className={SECONDARY} disabled={addFile.isPending} onClick={() => input.current?.click()}>
              <Upload size={16} /> Add a CSV file
            </button>
          )}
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

      {sample && (
        <Panel className="flex flex-wrap items-center gap-3 px-5 py-3.5">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-information-50 text-information-600">
            <FileText size={17} aria-hidden />
          </span>
          <div className="min-w-0 flex-1 basis-56">
            <div className="text-tiny font-semibold tracking-wider text-muted uppercase">File being mapped</div>
            <div className="font-semibold break-all text-heading">{sample.note}</div>
            {journey?.mapping?.method_note && !map.isFetching && (
              // Who decided: "Claude proposed, JEV (jev-1.14.0) decided, from 30 rows."
              <div className="mt-0.5 text-small text-muted">{journey.mapping.method_note}</div>
            )}
          </div>
          <button
            type="button"
            className={`${SMALL} disabled:opacity-50`}
            disabled={map.isFetching || !journey?.mapping}
            onClick={mapAgain}
            title="Map this file again with the current mapper. Your changes on this page are lost."
          >
            <RefreshCw size={12} aria-hidden /> Map again
          </button>
          <button type="button" className={`${SMALL} hover:border-error-100 hover:bg-error-50 hover:text-error-600`} onClick={removeSample}>
            <Trash2 size={12} aria-hidden /> Remove file
          </button>
        </Panel>
      )}

      {map.isFetching && <LoadingState title="Working out where each column goes" detail={sample?.note} expected="20 to 60 seconds with AI" slowAfter={90} />}
      {error && !map.isFetching && <StateMessage tone="error">Could not read this source: {error.message}</StateMessage>}
      {targets.error && <StateMessage tone="error">Could not load our column list: {targets.error.message}</StateMessage>}
      {!sample && (
        <StateMessage>
          {journey?.sampleProblem
            ? `${journey.sampleProblem} Add its file once as a CSV, and the next steps will use it too.`
            : journey
              ? `Add a CSV file for ${journey.name}, and the next steps will use it too.`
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
/** A column is mapped once it has a target, a column addition when it proposes a new DPD column
 * instead, else left to decide. A suggestion (mapping or addition) still needs approving. */
type Choice = { targets: string[]; addition: NewColumn | null; approved: boolean; editing: boolean }
type View = 'all' | 'mapped' | 'additions' | 'left'

const IN_VIEW: Record<Exclude<View, 'all'>, (c: Choice) => boolean> = {
  mapped: (c) => c.targets.length > 0,
  additions: (c) => c.targets.length === 0 && c.addition !== null,
  left: (c) => c.targets.length === 0 && c.addition === null,
}
const VIEW_LABEL: Record<Exclude<View, 'all'>, string> = { mapped: 'Mapped', additions: 'Column additions', left: 'Left to decide' }
// Mapped rows first, the least sure at the top; then the column additions; then the rest.
const RANK = { none: 0, medium: 1, high: 2 }
const rank = (c: ColumnMapping) => (c.targets.length ? RANK[c.confidence] : c.new_column ? 3 : 4)
const NAME = /^[A-Za-z][A-Za-z0-9_]*$/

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
          ? { targets: before[c.source_column] ?? [], addition: before[c.source_column] ? null : c.new_column ?? null, approved: true, editing: false }
          : { targets: c.targets, addition: c.new_column ?? null, approved: false, editing: false },
      ]),
    ),
  )
  // A clicked headline number shows its columns. The list is fixed when clicked, so a row
  // doesn't vanish the moment it is approved or changed.
  const [view, setView] = useState<{ kind: View; columns: string[] }>({ kind: 'all', columns: [] })
  const table = useRef<HTMLElement>(null)
  const [copied, setCopied] = useState('')
  const approve = useMutation({
    mutationFn: api.approveMapping,
    onSuccess: () =>
      updateJourney({
        columns: Object.fromEntries(result.columns.filter((c) => choices[c.source_column].targets.length).map((c) => [c.source_column, choices[c.source_column].targets])),
        missing: missing.map((t) => t.label),
      }),
  })

  const update = (column: string, change: Partial<Choice>) => {
    approve.reset()
    setCopied('')
    setChoices((all) => ({ ...all, [column]: { ...all[column], ...change } }))
  }

  const sorted = [...result.columns].sort((a, b) => rank(a) - rank(b))
  // What the mapper suggested, before anyone changed it.
  const suggested = result.columns.filter((c) => c.targets.length || c.new_column).length
  // A mapping saved before this field existed has none.
  const dropped = result.dropped ?? []

  const all = result.columns.map((c) => choices[c.source_column])
  const mapped = all.filter(IN_VIEW.mapped).length
  const additions = all.filter(IN_VIEW.additions).length
  const left = all.filter(IN_VIEW.left).length
  const suggestion = (c: Choice) => IN_VIEW.mapped(c) || IN_VIEW.additions(c)
  const toApprove = all.filter((c) => suggestion(c) && !c.approved).length
  // An addition needs a usable name before it can be approved.
  const badName = all.some((c) => IN_VIEW.additions(c) && !NAME.test(c.addition!.name))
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
        const choice = choices[c.source_column]
        const chosen = choice.targets
        const asSuggested = chosen.join() === c.targets.join()
        return {
          source_column: c.source_column,
          targets: chosen,
          how: asSuggested ? c.how : '',
          warnings: asSuggested ? c.warnings : [],
          new_column: chosen.length ? null : choice.addition,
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

  const show = (kind: Exclude<View, 'all'>) => {
    if (view.kind === kind) return setView({ kind: 'all', columns: [] })
    setView({ kind, columns: result.columns.filter((c) => IN_VIEW[kind](choices[c.source_column])).map((c) => c.source_column) })
    table.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
  const shown = view.kind === 'all' ? [] : result.columns.filter((c) => view.columns.includes(c.source_column)).sort((a, b) => rank(a) - rank(b))

  return (
    <>
      {suggested === 0 && <NothingMapped result={result} />}

      <KeyMetrics
        title={plural(result.columns.length, 'column')}
        hint="Click a number to check and change those columns."
        metrics={[
          { label: VIEW_LABEL.mapped, value: String(mapped), icon: ArrowRightLeft, tone: 'green', onClick: () => show('mapped'), active: view.kind === 'mapped' },
          { label: VIEW_LABEL.additions, value: String(additions), icon: Plus, tone: 'indigo', onClick: () => show('additions'), active: view.kind === 'additions' },
          { label: VIEW_LABEL.left, value: String(left), icon: CircleHelp, tone: 'orange', onClick: () => show('left'), active: view.kind === 'left' },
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

      <section ref={table} className="scroll-mt-6">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4">
          <SectionTitle>{view.kind === 'all' ? 'All columns' : `${VIEW_LABEL[view.kind]}: ${plural(shown.length, 'column')}`}</SectionTitle>
          {view.kind !== 'all' && (
            <button type="button" className="mb-3 text-small font-semibold text-action hover:text-action-hover" onClick={() => setView({ kind: 'all', columns: [] })}>
              Show all columns
            </button>
          )}
        </div>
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
              {view.kind !== 'all' && rows(shown)}
              {view.kind !== 'all' && shown.length === 0 && (
                <tr className="border-t border-divider">
                  <td colSpan={5} className="px-5 py-6 text-center text-muted">No columns here.</td>
                </tr>
              )}
              {view.kind === 'all' && rows(sorted)}
            </tbody>
          </table>
        </Panel>
      </section>

      {suggested > 0 && dropped.length > 0 && (
        <details className={DETAILS}>
          <summary className={SUMMARY}>
            <SearchX size={16} aria-hidden /> {plural(dropped.length, 'AI suggestion')} our checks removed
            <ChevronDown size={16} className="ml-auto transition group-open:rotate-180" aria-hidden />
          </summary>
          <Dropped items={dropped} />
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
          disabled={toApprove === 0}
          onClick={() => {
            approve.reset()
            setChoices((prev) =>
              Object.fromEntries(Object.entries(prev).map(([k, c]) => [k, suggestion(c) ? { ...c, approved: true, editing: false } : c])),
            )
          }}
        >
          <CheckCheck size={16} aria-hidden /> Approve all suggestions
        </button>
        <button type="button" className={PRIMARY} disabled={toApprove > 0 || badName || mapped + additions === 0 || !name.trim() || approve.isPending} onClick={submit}>
          {toApprove > 0
            ? `${plural(toApprove, 'suggestion')} to approve`
            : badName
              ? 'Give each new column a name'
              : mapped + additions === 0
                ? 'Map a column first'
                : approve.isPending ? 'Saving…' : <><Check size={16} aria-hidden /> Approve mapping</>}
        </button>
        {left > 0 && (
          <p className="w-full text-small text-muted">
            {plural(left, 'column')} left to decide {left === 1 ? "isn't" : "aren't"} loaded unless you map {left === 1 ? 'it' : 'them'}.
          </p>
        )}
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
              <button type="button" className={`${PRIMARY} ml-auto`} onClick={() => navigate('/decision')}>Continue to the decision <ArrowRight size={16} aria-hidden /></button>
            </div>
          </Panel>
        </section>
      )}
    </>
  )
}

/** When nothing is suggested, says why, so an empty result isn't a mystery. */
function NothingMapped({ result }: { result: MappingResult }) {
  const dropped = result.dropped ?? []
  const reasons = [
    result.method === 'rules' && `${result.method_note} Our rules found no column they know.`,
    `All ${plural(result.columns.length, 'column')} are left to decide: ${result.method === 'ai' ? 'the AI' : 'our rules'} found no column in our list for them, and no new column worth adding. Each one's reason is in the table below.`,
    dropped.length > 0 && `${plural(dropped.length, 'AI suggestion')} ${dropped.length === 1 ? 'was' : 'were'} removed by our checks:`,
  ].filter(Boolean) as string[]

  return (
    <section aria-live="polite" className="animate-rise">
      <SectionTitle>Why nothing was mapped</SectionTitle>
      <Panel className="space-y-2.5 px-5 py-4">
        {reasons.map((r) => (
          <p key={r} className="flex gap-2.5 text-body">
            <CircleHelp size={16} className="mt-1 shrink-0 text-action" aria-hidden /> {r}
          </p>
        ))}
        {dropped.length > 0 && <Dropped items={dropped} />}
        <p className="border-t border-divider pt-2.5 text-small text-muted">You can still choose a column for any of them in the table.</p>
      </Panel>
    </section>
  )
}

function Dropped({ items }: { items: string[] }) {
  return (
    <ul className="mt-3 list-disc space-y-1 pl-10 text-general text-body">
      {items.map((d) => <li key={d}>{d}</li>)}
    </ul>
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
  const isMapped = choice.targets.length > 0
  const addition = isMapped ? null : choice.addition
  const changed = choice.targets.join() !== suggested
  const confidence = CONFIDENCE[column.confidence]
  // The suggestion's advice only holds for the suggestion.
  const notes = addition
    ? [addition.description, column.reason]
    : changed || column.targets.length === 0 ? [column.reason] : [...column.warnings, column.how]
  const remove = () => onChange({ targets: [], addition: null, approved: false, editing: false })
  const edit = (change: Partial<NewColumn>) => onChange({ addition: { ...addition!, ...change } })

  return (
    <tr className={`border-t border-divider transition hover:bg-surface-hover ${(isMapped || addition) && !choice.approved ? 'bg-primary-50/30' : ''}`}>
      <td className={CELL}>
        <div className="font-semibold text-ink">{column.source_column}</div>
        <div className="max-w-56 truncate text-small text-muted">
          {column.examples[0] ?? 'Empty'} · {column.fill_pct}% filled
        </div>
      </td>
      <td className={`${CELL} text-ink`}>
        {addition && !choice.editing ? (
          <div className="space-y-1.5">
            <div className="text-tiny font-semibold tracking-wider text-secondary-600 uppercase">New DPD column</div>
            <label className="flex items-center gap-0.5 font-mono text-small">
              {addition.parent && <span className="text-muted">{addition.parent}.</span>}
              <input
                aria-label={`Name of the new column for ${column.source_column}`}
                value={addition.name}
                maxLength={80}
                onChange={(e) => edit({ name: e.target.value.trim() })}
                className={`h-8 w-52 rounded-md border bg-surface px-2 text-body shadow-low outline-none focus:ring-4 focus:ring-primary-100 ${NAME.test(addition.name) ? 'border-line focus:border-focus' : 'border-error-500'}`}
              />
            </label>
            <select
              aria-label={`Type of the new column for ${column.source_column}`}
              value={addition.type}
              onChange={(e) => edit({ type: e.target.value as NewColumn['type'] })}
              className="h-8 rounded-md border border-line bg-surface px-2 text-small text-body shadow-low outline-none focus:border-focus"
            >
              {(['text', 'number', 'date', 'boolean', 'list'] as const).map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>
        ) : choice.editing || !isMapped ? (
          <select
            aria-label={`Where ${column.source_column} goes`}
            value={choice.targets.join()}
            className="h-9 w-48 rounded-md border border-line bg-surface px-2.5 text-general text-body shadow-low outline-none focus:border-focus focus:ring-4 focus:ring-primary-100"
            // A column the person picks is their decision, so it counts as approved. Picking
            // nothing on a column addition keeps the addition.
            onChange={(e) => onChange({ targets: e.target.value ? e.target.value.split(',') : [], addition: e.target.value ? null : choice.addition, approved: !!e.target.value, editing: false })}
          >
            <option value="">Choose a column</option>
            {column.targets.length > 1 && <option value={suggested}>{column.targets.map(label).join(' and ')}</option>}
            {targets.map((t) => (
              <option key={t.id} value={t.id}>{t.label}</option>
            ))}
          </select>
        ) : (
          <span className="flex flex-col items-start gap-1.5">
            {choice.targets.map((t) => <span key={t} className="rounded-md bg-primary-50 px-2 py-0.5 font-medium whitespace-nowrap text-primary-700">{label(t)}</span>)}
          </span>
        )}
      </td>
      <td className={CELL}>
        {addition ? (
          <span className={`${PILL} border-secondary-100 bg-secondary-50 text-secondary-600`}><Plus size={11} aria-hidden /> New column</span>
        ) : !isMapped ? (
          <span className={`${PILL} border-line bg-neutral-50 text-muted`}>{column.fill_pct ? 'No match' : 'Empty'}</span>
        ) : changed ? (
          <span className={`${PILL} border-primary-100 bg-primary-50 text-action`}><Pencil size={11} aria-hidden /> Your choice</span>
        ) : (
          <span className={`${PILL} ${confidence.className}`}><span className={`size-1.5 rounded-full ${confidence.dot}`} aria-hidden /> {confidence.label}</span>
        )}
        {column.check && !changed && (
          // Which step of the ladder decided it (Claude proposes, JEV decides), and JEV's score.
          <p className="mt-1.5 text-small whitespace-nowrap text-muted" title="Which check decided this column">
            {column.check.step}
            {column.check.score != null ? ` · JEV ${column.check.score.toFixed(2)}` : column.check.by === 'rules' ? ' · rules' : ''}
          </p>
        )}
      </td>
      <td className={`${CELL} min-w-56 text-general text-body`}>
        <div className="space-y-1">{notes.filter(Boolean).map((n) => <p key={n}>{n}</p>)}</div>
      </td>
      <td className={`${CELL} w-52`}>
        {!isMapped && !addition ? (
          <span className="text-small text-muted">Choose a column to map it</span>
        ) : (
          <span className="flex flex-wrap items-center gap-1.5">
            {choice.approved ? (
              <span className={`${PILL} border-success-100 bg-success-50 text-success-600`}><Check size={12} strokeWidth={3} aria-hidden /> Approved</span>
            ) : (
              <button
                type="button"
                disabled={!!addition && !NAME.test(addition.name)}
                className={`${SMALL} border-success-100 bg-success-50 text-success-600 hover:border-success-500 hover:bg-success-50 hover:text-success-600 disabled:opacity-50`}
                onClick={() => onChange({ approved: true, editing: false })}
              >
                <Check size={12} strokeWidth={3} aria-hidden /> Approve
              </button>
            )}
            {!choice.editing && (
              <button type="button" className={SMALL} onClick={() => onChange({ editing: true })}>
                <Pencil size={11} aria-hidden /> {addition ? 'Map to existing' : 'Change'}
              </button>
            )}
            <button type="button" className={SMALL} onClick={remove} title="It moves to Left to decide"><X size={12} aria-hidden /> Remove</button>
          </span>
        )}
      </td>
    </tr>
  )
}
