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

/** A DPD column to add for a source column no existing DPD column holds. */
export interface NewColumn {
  name: string
  /** The existing DPD group it goes inside (certification, ...), or '' for the top level. */
  parent: string
  type: 'text' | 'number' | 'date' | 'boolean' | 'list'
  description: string
}

export interface ColumnMapping {
  source_column: string
  /** mapped: it has a target (confidence "none" means check it). column_addition: no DPD column
   * holds it, so new_column proposes one to add. left_to_decide: no target yet. */
  decision: 'mapped' | 'column_addition' | 'left_to_decide'
  targets: string[]
  confidence: 'high' | 'medium' | 'none'
  reason: string
  how: string
  warnings: string[]
  fill_pct: number
  distinct: number
  examples: string[]
  new_column?: NewColumn | null
}

export interface MappingResult {
  source_type: string
  /** The rows the mapping looked at: 30 picked from the file. */
  rows_checked: number
  /** Every row in the file sent. */
  rows_in_file: number
  columns: ColumnMapping[]
  missing_core: string[]
  unique_key: string[]
  warnings: string[]
  needs_ai: string[]
  summary: Record<'mapped' | 'column_addition' | 'left_to_decide', number>
  method: 'ai' | 'rules'
  method_note: string
  draft_code: string
  /** Filled only when the AI mapped the file. */
  source_summary: string
  looks_like_profiles: boolean | null
  /** AI suggestions our checks removed, and why. */
  dropped: string[]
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
  /** A new DPD column to add for it, when it has no targets. */
  new_column?: NewColumn | null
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

export interface RecommendedSource {
  name: string
  url: string
  kind: 'official_file' | 'official_api' | 'public_directory' | 'association' | 'data_vendor'
  covers: string
  size: string
  fields: string[]
  why: string
  watch_out: string
  access: 'opens' | 'needs_permission' | 'not_confirmed'
  already_collected: boolean
}

export interface Recommendation {
  need: string
  place: string
  understood: string
  sources: RecommendedSource[]
}

export interface Sample {
  csv: string
  rows: number
  note: string
  invented: boolean
}

export interface ValueResult {
  source_name: string
  place: string
  total: number
  compared: number
  sampled: boolean
  new: number
  already: number
  unsure: number
  new_low_pct: number
  new_high_pct: number
  value: 'high' | 'medium' | 'low'
  reason: string
  groups: {
    label: string
    in_source: number
    in_draup: number | null
    new: number
    already: number
    unsure: number
    new_pct: number
    job_family: string | null
    job_role: string | null
  }[]
  breakdowns: { title: string; items: { label: string; in_source: number; new_pct: number }[]; others: number }[]
  card: ValueCard | null
  have: { label: string; have: number; of: number }[]
  fills: string[]
  brings: string[]
  missing: string[]
  left_out: { label: string; count: number }[]
  /** Draup's own counts were taken out, so new, already and unsure are 0. */
  counts_hidden: boolean
  checked_at: string
}

/** One person from the sample, as a profile. */
export interface ValueCard {
  name: string
  title: string
  company: string
  location: string
  skills: string[]
  education: string
  licence: string
  licence_number: string
  licence_expires: string
  job_family: string | null
  job_role: string | null
}
