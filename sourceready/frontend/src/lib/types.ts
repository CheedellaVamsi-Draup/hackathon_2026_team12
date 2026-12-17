// Mirrors backend/app/schemas.py. Change the Pydantic model first, then this.

export interface Company {
  id: string
  name: string
  industry: string
  headcount: number
  hq_country: string
}

export interface CompanyList {
  items: Company[]
  total: number
}

export interface ColumnMapping {
  source_column: string
  decision: 'map' | 'skip' | 'review'
  targets: string[]
  confidence: 'high' | 'medium' | 'none'
  reason: string
  how: string
  warnings: string[]
  fill_pct: number
  distinct: number
  examples: string[]
}

export interface MappingResult {
  source_type: string
  rows_checked: number
  columns: ColumnMapping[]
  missing_core: string[]
  unique_key: string[]
  warnings: string[]
  needs_ai: string[]
  summary: Record<'map' | 'skip' | 'review', number>
  method: 'ai' | 'rules'
  method_note: string
  draft_code: string
}

export interface Target {
  id: string
  label: string
  core: boolean
}

export interface ApprovedColumn {
  source_column: string
  targets: string[]
  how: string
  warnings: string[]
}

export interface Approval {
  source_name: string
  source_type: string
  rows_checked: number
  columns: ApprovedColumn[]
  warnings: string[]
}

export interface ApprovalResult {
  ticket_text: string
}

export interface HarvestResult {
  url: string
  kind: 'file' | 'page'
  result: 'easy' | 'medium' | 'blocked' | 'wrong_page' | 'unknown'
  needs_approval: boolean
  already_collected: boolean
  reason: string
  who: string | null
  people: { name: string; title: string; company: string; location: string }[]
  fields: { label: string; example: string | null }[]
  route: { title: string; owner: string; steps: string[]; link: string | null } | null
  alternatives: { name: string; url: string; kind: 'official_file' | 'official_api' | 'similar_source'; why: string; opens: boolean; already_collected: boolean }[]
  similar_to: string | null
  read_by: 'ai' | 'rules'
  facts: { label: string; value: string }[]
  checks: { name: string; status: 'pass' | 'warn' | 'fail' | 'not_checked'; detail: string }[]
  checked_at: string
}

export interface HarvestExample {
  name: string
  invented: boolean
  result: HarvestResult
}
