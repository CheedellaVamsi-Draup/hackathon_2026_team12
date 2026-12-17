import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Building2, Factory, Globe, Users } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { KeyMetrics, Panel, SectionTitle, StateMessage } from '../components/ui'
import type { Metric } from '../components/ui'
import { api } from '../lib/api'
import type { Company } from '../lib/types'

const COLUMNS = [
  { label: 'Company', className: '' },
  { label: 'Industry', className: '' },
  { label: 'Headquarters', className: 'hidden sm:table-cell' },
  { label: 'Headcount', className: 'text-right' },
]

export default function CompaniesPage() {
  // The navbar search box writes ?q=.
  const [params] = useSearchParams()
  const q = params.get('q') ?? ''
  const { data, isPending, error } = useQuery({
    queryKey: ['companies', q],
    queryFn: () => api.companies(q),
    // Keep showing the last results while the next search loads, instead of flashing "Loading".
    placeholderData: keepPreviousData,
  })

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-h2 font-semibold text-heading">Companies</h1>
        <p className="text-muted">
          {q ? (
            <>
              Showing matches for “{q}”.{' '}
              <Link to="/companies" className="text-action hover:text-action-hover">
                Clear search
              </Link>
            </>
          ) : (
            'Example page served from mock data in the backend.'
          )}
        </p>
      </div>

      {isPending && <StateMessage>Loading…</StateMessage>}
      {error && <StateMessage tone="error">Could not load companies: {error.message}</StateMessage>}

      {data && (
        <>
          <KeyMetrics title="Headline numbers" metrics={headline(data.items)} />

          <section>
            <SectionTitle>All companies</SectionTitle>
            <Panel className="overflow-x-auto">
              <table className="w-full text-left">
                <thead className="bg-table-head">
                  <tr>
                    {COLUMNS.map((col) => (
                      <th
                        key={col.label}
                        className={`h-11 border-r border-divider px-4 text-general font-medium whitespace-nowrap text-muted last:border-r-0 ${col.className}`}
                      >
                        {col.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((c) => (
                    <tr key={c.id} className="h-14 border-t border-divider hover:bg-surface-hover">
                      <td className="border-r border-divider px-4">
                        <Link
                          to={`/companies/${c.id}`}
                          className="text-h3 font-medium text-ink hover:text-action"
                        >
                          {c.name}
                        </Link>
                      </td>
                      <td className="border-r border-divider px-4 text-ink">{c.industry}</td>
                      <td className="hidden border-r border-divider px-4 text-ink sm:table-cell">
                        {c.hq_country}
                      </td>
                      <td className="px-4 text-right text-ink tabular-nums">
                        {c.headcount.toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {data.total === 0 && <p className="px-4 py-10 text-center text-muted">No companies match.</p>}
            </Panel>
          </section>
        </>
      )}
    </div>
  )
}

function headline(items: Company[]): Metric[] {
  const headcount = items.reduce((sum, c) => sum + c.headcount, 0)
  return [
    { label: 'Companies', value: items.length.toLocaleString(), icon: Building2, tone: 'indigo' },
    { label: 'Total headcount', value: headcount.toLocaleString(), icon: Users, tone: 'green' },
    { label: 'Industries', value: String(new Set(items.map((c) => c.industry)).size), icon: Factory, tone: 'yellow' },
    { label: 'Countries', value: String(new Set(items.map((c) => c.hq_country)).size), icon: Globe, tone: 'red' },
  ]
}
