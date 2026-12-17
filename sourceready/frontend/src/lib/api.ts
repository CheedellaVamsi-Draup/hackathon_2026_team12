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
  Recommendation,
  Sample,
  Target,
  ValueResult,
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
    // FastAPI puts the reason in {"detail": "..."}; fall back to the status line.
    const body = await res.json().catch(() => null)
    const detail = typeof body?.detail === 'string' ? body.detail : `${res.status} ${res.statusText}`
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
  mapText: (csv: string, name: string) =>
    request<MappingResult>(`/mapping?source_name=${encodeURIComponent(name)}`, {
      method: 'POST',
      body: csv,
      headers: { 'Content-Type': 'text/csv' },
    }),
  recommend: (need: string, place: string) => post<Recommendation>('/recommend', { need, place }),
  agentStart: (country: string, family: string) => post<AgentRun>('/agents/runs', { country, family }),
  agentRun: (id: string) => get<AgentRun>(`/agents/runs/${encodeURIComponent(id)}`),
  agentExamples: () => get<AgentExample[]>('/agents/examples'),
  agentExample: (key: string) => get<AgentResult>(`/agents/examples/${encodeURIComponent(key)}`),
  gapCountries: (frontline: boolean) => get<GapCountries>(`/gaps/countries?frontline=${frontline}`),
  gapAnalyse: (country: string, frontline: boolean) => post<GapAnalysis>('/gaps/analyse', { country, frontline }),
  gapFamily: (country: string, family: string) =>
    get<GapFamilyDetail>(`/gaps/family?country=${encodeURIComponent(country)}&family=${encodeURIComponent(family)}`),
  catalogue: () => get<CatalogueSource[]>('/catalogue'),
  recommendExamples: () => get<Recommendation[]>('/recommend/examples'),
  sample: (from: { url?: string; example?: string }) => post<Sample>('/harvestability/sample', from),
  valuePlaces: () => get<string[]>('/value/places'),
  value: (body: { csv: string; place: string; source_name: string; columns: Record<string, string[]> }) => post<ValueResult>('/value', body),
  valueExample: () => get<ValueResult>('/value/example'),
  approveMapping: (approval: Approval) =>
    request<ApprovalResult>('/mapping/approve', {
      method: 'POST',
      body: JSON.stringify(approval),
      headers: { 'Content-Type': 'application/json' },
    }),
  checkHarvestability: (url: string) =>
    request<HarvestResult>('/harvestability', {
      method: 'POST',
      body: JSON.stringify({ url }),
      headers: { 'Content-Type': 'application/json' },
    }),
  harvestabilityExamples: () => get<HarvestExample[]>('/harvestability/examples'),
  company: (id: string) => get<Company>(`/companies/${encodeURIComponent(id)}`),
}
