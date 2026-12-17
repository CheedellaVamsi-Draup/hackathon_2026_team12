import { CircleCheck } from 'lucide-react'
import type { HarvestResult, SampleColumn } from '../lib/types'
import { Panel, SectionTitle } from './ui'

/** A few people the check saw on the source, and every column the source gives. */
export function WhatWeGet({ result, columns, invented }: { result: HarvestResult; columns: SampleColumn[]; invented: boolean }) {
  return (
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
        <div className="space-y-3 px-5 py-4">
          <p className="font-semibold text-ink">All {columns.length} columns from this source</p>
          <ul className="flex flex-wrap gap-2">
            {columns.map((c) => (
              <li key={c.name} title={c.example ?? 'Empty in the sample'} className={`inline-flex max-w-full items-center gap-1.5 rounded-sm border px-1.5 py-0.5 text-small font-medium ${c.example ? 'border-success-100 bg-success-50 text-ink' : 'border-line bg-neutral-50 text-muted'}`}>
                {c.example && <CircleCheck size={14} className="shrink-0 text-success-600" aria-hidden />} <span className="min-w-0 break-words">{c.name}</span>
              </li>
            ))}
          </ul>
        </div>
      </Panel>
      {result.people.length > 0 && result.read_by === 'ai' && !invented && <p className="mt-2 text-small text-muted">People read by AI. They were found on the pages we opened.</p>}
    </section>
  )
}
