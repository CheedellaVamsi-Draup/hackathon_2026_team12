import type {
  Approval,
  ApprovalResult,
  Company,
  CompanyList,
  HarvestExample,
  HarvestResult,
  MappingResult,
  Target,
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

export const api = {
  companies: (q = '') => get<CompanyList>(`/companies?q=${encodeURIComponent(q)}`),
  mappingSample: () => get<MappingResult>('/mapping/sample'),
  mappingTargets: () => get<Target[]>('/mapping/targets'),
  mapFile: (file: File) =>
    request<MappingResult>(`/mapping?source_name=${encodeURIComponent(file.name)}`, {
      method: 'POST',
      body: file,
      headers: { 'Content-Type': 'text/csv' },
    }),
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
