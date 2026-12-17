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
  /** Which step of the ladder decided it, and JEV's score. Null when JEV did not run. */
  check?: MappingCheck | null
}

/** Claude proposes, JEV decides, code applies the ladder (backend ai_mapping/ladder.py). */
export interface MappingCheck {
  by: 'jev' | 'claude' | 'rules'
  /** "JEV's pick", "Second check", "Claude's pick, JEV unsure", "New column · ...", "Empty", ... */
  step: string
  /** JEV's number for that step, 0 to 1. */
  score?: number | null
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
  /** When this answer was kept by the backend's page cache; absent for a fresh one. */
  saved_at?: string | null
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
  saved: boolean
}

export interface TicketResult {
  /** null: `url` is Jira's form, filled in, and the person presses Create. */
  key: string | null
  url: string
}

export interface PeopleShares {
  items: { label: string; people: number; pct: number }[]
  /** More values that are not listed. */
  others: number
}

/** Who a source would add. */
export interface PeopleResult {
  people: number | null
  about: boolean
  at_least: boolean
  note: string
  /** People the shares are worked out from. */
  read: number
  whole: boolean
  /** Kinds and places are counted over the whole source. */
  counted: boolean
  kinds: PeopleShares
  places: PeopleShares
  fields: { label: string; pct: number }[]
  left_out: { label: string; count: number }[]
  /** When this answer was kept by the backend's page cache; absent for a fresh one. */
  saved_at?: string | null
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
  /** When this answer was kept by the backend's page cache; absent for a fresh one. */
  saved_at?: string | null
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

/** One source from the team's catalogue, already researched. `url` is "" when it names no single site. */
export interface CatalogueSource {
  id: string
  section: string
  name: string
  where: string
  links: string[]
  url: string
  primacy: string
  who_enters_it: string
  gives: string
  why_add_it: string
  platform_benefit: string
  access: string
  verdict: string
  tone: 'green' | 'amber' | 'red' | 'untested'
  note: string
  priority: string
  /** 1 is shown first in its group. */
  top: number | null
}

export interface Recommendation {
  need: string
  place: string
  understood: string
  sources: RecommendedSource[]
  /** When this answer was kept by the backend's page cache; absent for a fresh one. */
  saved_at?: string | null
}

export interface SampleColumn {
  name: string
  /** The first value in the sample. */
  example: string | null
}

// Step 0 of Find a source: where our people data is thin.
export interface GapTotals {
  workforce: number
  profiles: number
  missing: number
  /** Capped per family: profiles above one family's estimate don't fill another. */
  coverage_pct: number | null
}

export interface GapCountry extends GapTotals {
  country: string
}

export interface GapCountries {
  as_of: string
  frontline: boolean
  countries: GapCountry[]
  without_estimate: string[]
}

export interface GapFamily {
  name: string
  occupation: string
  frontline: boolean
  workforce: number
  profiles: number
  coverage_pct: number
  missing: number
  /** More profiles than the estimate: the estimate may be low or profiles over-tagged. */
  over_estimate: boolean
  known_loaded: number
  known_leads: number
  known_dead: number
}

export interface GapAnalysis {
  country: string
  /** stored: the country's file in gap_data/ (real numbers, measured once through Trino). saved: no file, families only, numbers 0. */
  source: 'stored' | 'saved'
  as_of: string
  note: string
  frontline: boolean
  totals: GapTotals
  /** Largest gap first. */
  families: GapFamily[]
  /** Implausible estimates left out of the ranking. */
  hidden: string[]
  no_family: number
}

export interface KnownSource {
  name: string
  url: string | null
  kind: 'loaded' | 'lead' | 'dead' | 'commercial' | 'not_people'
  status: string
  state: string | null
  access: string | null
}

export interface GapFamilyDetail {
  country: string
  family: string
  occupation: string
  frontline: boolean
  definition: string
  workforce: number
  profiles: number
  coverage_pct: number
  missing: number
  over_estimate: boolean
  rank: number
  of: number
  /** stored: the country's file in gap_data/ (real numbers, measured once through Trino). saved: no file, families only, numbers 0. */
  source: 'stored' | 'saved'
  as_of: string
  known: KnownSource[]
  look_first: string[]
  roles: string[]
  /** Goes in the search's "People" box. */
  need: string
  /** Goes in its "Place" box. */
  place: string
}

// Step 1 of Find a source: the agent team.
export interface AgentHarvest {
  verdict: string | null
  download_url: string | null
  format: string | null
  pattern: string | null
  effort: string | null
  conditions: string[]
}

/** One source and what each agent found: scout, analyst, team lead, harvester. */
export interface AgentSource {
  id: string
  name: string
  url: string | null
  publisher: string | null
  source_type: string | null
  region: string | null
  roles: string[]
  access: string | null
  why: string | null
  evidence: { url: string; quote: string }[]
  people_in_scope: string | null
  records_basis: string | null
  legal: string | null
  legal_basis: string | null
  new_people: string | null
  issues: string[]
  /** shortlist | hold | needs_info | reject, or profiled / found when the team lead didn't decide. */
  decision: string
  score: number | null
  rationale: string | null
  gate_failed: string | null
  harvest: AgentHarvest | null
}

export interface AgentResult {
  key: string
  country: string
  family: string
  deep: boolean
  counts: Record<string, number>
  /** Shortlisted first, then held, then the rest. */
  sources: AgentSource[]
  recommendation: string | null
  partners: { name: string; holder: string | null; people: string | null; why: string | null }[]
  searches: string[]
  rejected_on_sight: Record<string, string>[]
  cost_usd: number | null
  finished: string | null
  /** One of the saved 17 Dec runs, not a live one. */
  saved: boolean
  /** Agents that gave no usable answer; the run went on without them. */
  problems?: string[]
}

export interface AgentRun {
  id: string
  country: string
  family: string
  deep: boolean
  /** starting, scouts, analyst, team lead, harvester, done or failed. */
  stage: string
  started: string
  finished: string | null
  error: string | null
  candidates: number | null
  cost: { usd: number; calls: number; searches: number; fetches: number }
  result: AgentResult | null
}

/** A saved run: Chetan's from 17 Dec, or one of ours kept in the repo. Newest first. */
export interface AgentExample {
  key: string
  country: string
  family: string
  deep: boolean
  counts: Record<string, number>
  finished: string | null
  cost_usd: number | null
}

export interface Sample {
  csv: string
  /** What goes to column mapping. */
  columns: SampleColumn[]
  rows: number
  note: string
  invented: boolean
  /** Rows in the whole source, when only the first ones are in csv. */
  total: number | null
  total_estimated: boolean
  /** When this answer was kept by the backend's page cache; absent for a fresh one. */
  saved_at?: string | null
}

