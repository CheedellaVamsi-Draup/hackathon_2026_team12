import type {
  AgentExample,
  AgentResult,
  AgentRun,
  Approval,
  ApprovalResult,
  CatalogueSource,
  Company,
  CompanyList,
  GapAnalysis,
  GapCountries,
  GapFamilyDetail,
  HarvestExample,
  HarvestResult,
  MappingResult,
  PeopleResult,
  Sample,
  Target,
  TicketResult,
} from './types'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

// One typed function per backend endpoint. Paths are relative: Vite proxies /api to FastAPI.
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, init)
  if (!res.ok) {
    // FastAPI puts the reason in {"detail": "..."}, or for a refused request body in a list of
    // {"loc": [..., "source_name"], "msg": "..."}; fall back to the status line.
    const body = await res.json().catch(() => null)
    const fields = Array.isArray(body?.detail)
      ? (body.detail as { loc?: unknown[]; msg?: string }[])
          .map((d) => `${String(d.loc?.[d.loc.length - 1] ?? '').replace(/_/g, ' ')}: ${d.msg ?? ''}`.replace(/^: /, ''))
          .join('; ')
      : ''
    const detail = typeof body?.detail === 'string' ? body.detail : fields || `${res.status} ${res.statusText}`
    throw new ApiError(res.status, detail)
  }
  return (await res.json()) as T
}

const get = <T>(path: string) => request<T>(path)
const post = <T>(path: string, body: unknown) =>
  request<T>(path, { method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } })

export const api = {
  companies: (q = '') => get<CompanyList>(`/companies?q=${encodeURIComponent(q)}`),
  mappingTargets: () => get<Target[]>('/mapping/targets'),
  /** fresh: map it again instead of reusing the kept mapping of the same file (Map again). */
  mapText: (csv: string, name: string, fresh = false) =>
    request<MappingResult>(`/mapping?source_name=${encodeURIComponent(name)}${fresh ? '&fresh=true' : ''}`, {
      method: 'POST',
      body: csv,
      headers: { 'Content-Type': 'text/csv' },
    }),
  agentStart: (country: string, family: string) => post<AgentRun>('/agents/runs', { country, family }),
  agentRun: (id: string) => get<AgentRun>(`/agents/runs/${encodeURIComponent(id)}`),
  agentExamples: () => get<AgentExample[]>('/agents/examples'),
  agentExample: (key: string) => get<AgentResult>(`/agents/examples/${encodeURIComponent(key)}`),
  gapCountries: (frontline: boolean) => get<GapCountries>(`/gaps/countries?frontline=${frontline}`),
  gapAnalyse: (country: string, frontline: boolean) => post<GapAnalysis>('/gaps/analyse', { country, frontline }),
  gapFamily: (country: string, family: string) =>
    get<GapFamilyDetail>(`/gaps/family?country=${encodeURIComponent(country)}&family=${encodeURIComponent(family)}`),
  catalogue: () => get<CatalogueSource[]>('/catalogue'),
  sample: (from: { url?: string; example?: string }) => post<Sample>('/harvestability/sample', from),
  approveMapping: (approval: Approval) =>
    request<ApprovalResult>('/mapping/approve', {
      method: 'POST',
      body: JSON.stringify(approval),
      headers: { 'Content-Type': 'application/json' },
    }),
  createTicket: (body: { approval: Approval; about: string[] }) => post<TicketResult>('/ticket', body),
  people: (body: { csv: string; columns: Record<string, string[]>; url?: string; example?: string; total?: number | null; total_estimated?: boolean; stated?: string }) =>
    post<PeopleResult>('/people', body),
  /** fresh: check the link again instead of reusing the kept check (Check again). */
  checkHarvestability: (url: string, reuse = false, fresh = false) =>
    request<HarvestResult>('/harvestability', {
      method: 'POST',
      body: JSON.stringify({ url, reuse, fresh }),
      headers: { 'Content-Type': 'application/json' },
    }),
  harvestabilityExamples: () => get<HarvestExample[]>('/harvestability/examples'),
  company: (id: string) => get<Company>(`/companies/${encodeURIComponent(id)}`),
}
