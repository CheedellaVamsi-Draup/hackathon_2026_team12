import { Check, Compass, Library } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import AgentTeam from '../components/AgentTeam'
import { CountryStep, FamilyStep } from '../components/GapFinder'
import SourceCatalogue from '../components/SourceCatalogue'
import { PageHeader } from '../components/ui'

export default function RecommendPage() {
  const [params, setParams] = useSearchParams()
  // The gap finder: the country measured, the family chosen, and whether only frontline jobs count.
  const country = params.get('country') ?? ''
  const family = params.get('family') ?? ''
  const frontline = params.get('jobs') !== 'all'
  // The agent team's run, or saved example, for the chosen family.
  const run = params.get('run') ?? ''
  // The other way in: choosing a known source from the team's catalogue.
  const catalogue = params.get('view') === 'catalogue'
  // The open tab. Without one, the furthest the person has got.
  const tab = (params.get('tab') as Tab | null) ?? (run ? 'source' : family ? 'family' : 'country')
  // Changes some of the address bar's values and keeps the rest.
  const change = (values: Record<string, string>) =>
    setParams((now) => {
      const next = new URLSearchParams(now)
      Object.entries(values).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)))
      return next
    })

  return (
    <div className="space-y-8">
      <PageHeader step={1} title="Find a source to check">
        Start where Draup has too few profiles and let the agent team search for a source that fills the gap, or pick
        one the team has already researched. Have a link already?{' '}
        <Link to="/harvest" className="font-medium text-action hover:underline">Check it directly</Link>.
      </PageHeader>

      <ModeSwitch catalogue={catalogue} onChange={(c) => change({ view: c ? 'catalogue' : '' })} />

      {catalogue ? (
        <SourceCatalogue picked={params.get('pick') ?? ''} onPick={(id) => change({ pick: id })} />
      ) : <>
      <Tabs
        tab={tab}
        tabs={[
          { id: 'country', label: 'Country', value: country, done: country !== '' },
          { id: 'family', label: 'Job family', value: family, done: family !== '', disabled: country === '' },
          { id: 'source', label: 'Source', value: run ? 'Agent team results' : '', done: false, disabled: family === '' },
        ]}
        onTab={(t) => change({ tab: t })}
      />

      {tab === 'country' && (
        <CountryStep
          country={country}
          frontline={frontline}
          onFrontline={(f) => change({ jobs: f ? '' : 'all', family: '', run: '' })}
          onMeasure={(c) => change({ country: c, family: '', run: '', tab: 'country' })}
          onNext={() => change({ tab: 'family' })}
        />
      )}
      {tab === 'family' && (
        <FamilyStep
          country={country}
          family={family}
          frontline={frontline}
          onFamily={(f) => change({ family: f, run: '' })}
          onNext={() => change({ tab: 'source' })}
          onBack={() => change({ tab: 'country' })}
        />
      )}
      {tab === 'source' && <AgentTeam country={country} family={family} run={run} onRun={(r) => change({ run: r })} />}
      </>}
    </div>
  )
}

type Tab = 'country' | 'family' | 'source'

/** Two ways into step 1: find a gap and search for it, or choose a known source from the catalogue. */
function ModeSwitch({ catalogue, onChange }: { catalogue: boolean; onChange: (catalogue: boolean) => void }) {
  const modes = [
    { on: false, icon: Compass, label: 'Start from a data gap', hint: 'Pick a country and job family, then search' },
    { on: true, icon: Library, label: 'Browse known sources', hint: 'Datasets the team has already researched' },
  ]
  return (
    <div role="tablist" aria-label="How to find a source" className="grid gap-1 rounded-lg bg-neutral-100 p-1 sm:inline-grid sm:grid-cols-2">
      {modes.map(({ on, icon: Icon, label, hint }) => {
        const active = on === catalogue
        return (
          <button
            key={label}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(on)}
            className={`flex items-center gap-3 rounded-md px-3.5 py-2 text-left transition-colors ${active ? 'bg-surface text-heading shadow-mid' : 'text-muted hover:text-heading'}`}
          >
            <Icon size={16} className={`shrink-0 ${active ? 'text-action' : ''}`} aria-hidden />
            <span>
              <span className="block font-medium">{label}</span>
              <span className="block text-small text-muted">{hint}</span>
            </span>
          </button>
        )
      })}
    </div>
  )
}

/** The three tabs of Find a source: Country, then Job family, then Source. */
function Tabs({ tab, tabs, onTab }: {
  tab: Tab
  tabs: { id: Tab; label: string; value: string; done: boolean; disabled?: boolean }[]
  onTab: (t: Tab) => void
}) {
  return (
    <nav aria-label="Find a source" className="grid gap-2 sm:grid-cols-3">
      {tabs.map((t, i) => {
        const active = t.id === tab
        return (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={active}
            disabled={t.disabled}
            onClick={() => onTab(t.id)}
            className={`flex min-w-0 items-center gap-3 rounded-lg border px-4 py-3 text-left transition disabled:cursor-not-allowed disabled:opacity-50 ${
              active ? 'border-primary-400 bg-surface shadow-low' : 'border-line bg-surface hover:border-neutral-300'
            }`}
          >
            <span className={`flex size-6 shrink-0 items-center justify-center rounded-full text-tiny font-semibold ${
              active ? 'bg-action text-surface' : t.done ? 'bg-success-500 text-surface' : 'border border-neutral-300 bg-surface text-muted'
            }`}
            >
              {t.done && !active ? <Check size={14} strokeWidth={3} aria-label="done" /> : i + 1}
            </span>
            <span className="min-w-0">
              <span className="block font-medium text-heading">{t.label}</span>
              <span className="block truncate text-small text-muted">{t.value || (t.disabled ? 'Choose a country first' : 'Not chosen yet')}</span>
            </span>
          </button>
        )
      })}
    </nav>
  )
}
