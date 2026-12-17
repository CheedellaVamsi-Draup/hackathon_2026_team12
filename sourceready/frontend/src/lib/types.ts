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
}

export interface Recommendation {
  need: string
  place: string
  understood: string
  sources: RecommendedSource[]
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
  /** trino: asked live. saved: the saved figures, because Trino couldn't be reached (see note). */
  source: 'trino' | 'saved'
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
  source: 'trino' | 'saved'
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
