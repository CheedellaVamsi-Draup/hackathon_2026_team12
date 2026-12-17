import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Factory, Globe, Users } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { KeyMetrics, Panel, StateMessage, Tag } from '../components/ui'
import { api } from '../lib/api'

export default function CompanyDetailPage() {
  const { id = '' } = useParams()
  const { data, isPending, error } = useQuery({
    queryKey: ['company', id],
    queryFn: () => api.company(id),
  })

  return (
    <div className="space-y-6">
      <Link to="/companies" className="inline-flex items-center gap-1 text-general text-action hover:text-action-hover">
        <ArrowLeft size={16} /> Companies
      </Link>

      {isPending && <StateMessage>Loading…</StateMessage>}
      {error && <StateMessage tone="error">{error.message}</StateMessage>}

      {data && (
        <>
          <Panel className="p-4">
            <h1 className="text-h2 font-semibold text-heading">{data.name}</h1>
            <div className="mt-2 flex flex-wrap gap-2">
              <Tag>{data.industry}</Tag>
              <Tag>{data.hq_country}</Tag>
            </div>
          </Panel>

          <KeyMetrics
            title="Headline numbers"
            metrics={[
              { label: 'Headcount', value: data.headcount.toLocaleString(), icon: Users, tone: 'green' },
              { label: 'Industry', value: data.industry, icon: Factory, tone: 'yellow' },
              { label: 'Headquarters', value: data.hq_country, icon: Globe, tone: 'indigo' },
            ]}
          />
        </>
      )}
    </div>
  )
}
