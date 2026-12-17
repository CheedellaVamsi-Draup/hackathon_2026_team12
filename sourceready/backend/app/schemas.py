"""The API contract. The frontend mirrors these in frontend/src/lib/types.ts.

Change a model here first, then update the matching TypeScript type.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class Company(BaseModel):
    id: str
    name: str
    industry: str
    headcount: int
    hq_country: str


class CompanyList(BaseModel):
    items: list[Company]
    total: int


class NewColumn(BaseModel):
    """A DPD column to add for a source column no existing DPD column holds."""

    name: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    parent: str = ""  # the existing DPD group it goes inside (certification, ...), or "" for the top level
    type: Literal["text", "number", "date", "boolean", "list"]
    description: str = ""


class MappingCheck(BaseModel):
    """Which step of the ladder (ai_mapping/ladder.py) decided a column, and with what score."""

    by: Literal["jev", "claude", "rules"]
    step: str  # "JEV's pick", "Second check", "Claude's pick, JEV unsure", "New column · ...", "Empty", ...
    score: float | None = None  # JEV's number for that step, 0 to 1


class ColumnMapping(BaseModel):
    source_column: str
    # mapped: it has a target (confidence "none" means check it). column_addition: no DPD column
    # holds it, so new_column proposes one to add. left_to_decide: no target yet.
    decision: Literal["mapped", "column_addition", "left_to_decide"]
    targets: list[str]
    confidence: Literal["high", "medium", "none"]
    reason: str
    how: str
    warnings: list[str]
    fill_pct: float
    distinct: int
    examples: list[str]
    new_column: NewColumn | None = None
    check: MappingCheck | None = None  # None when JEV did not run (MAPPING_USE_JEV=0)


class MappingResult(BaseModel):
    source_type: str
    rows_checked: int  # the rows the mapping looked at (30 picked from the file)
    rows_in_file: int  # every row in the file sent
    columns: list[ColumnMapping]
    missing_core: list[str]
    unique_key: list[str]
    warnings: list[str]
    needs_ai: list[str]
    summary: dict[str, int]
    method: Literal["ai", "rules"]
    method_note: str
    draft_code: str
    # Filled only when the AI mapped the file.
    source_summary: str = ""
    looks_like_profiles: bool | None = None
    dropped: list[str] = Field(default_factory=list, description="AI suggestions our checks removed, and why")
    saved_at: str | None = None  # when this answer was kept (page_cache); None for a fresh one


class Target(BaseModel):
    id: str
    label: str
    core: bool


class ApprovedColumn(BaseModel):
    """What the product manager decided: targets, or a new DPD column to add, or neither (the
    column is not mapped, so not loaded)."""

    source_column: str
    targets: list[str]
    how: str = ""
    warnings: list[str] = []
    new_column: NewColumn | None = None


class Approval(BaseModel):
    # Up to 300: an agent-found source can be named at length ("Texas Dept of Agriculture – Structural Pest
    # Control Service current licence CSVs (certified applicators, ...)" is 130). Files cut it to 60, Jira to 250.
    source_name: str = Field(min_length=1, max_length=300)
    source_type: str = "profile"
    rows_checked: int
    columns: list[ApprovedColumn]
    warnings: list[str] = []


class ApprovalResult(BaseModel):
    saved: bool = True


class HarvestRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2000, examples=["https://www.tdlr.texas.gov/dbproduction2/ltlicfile.csv"])
    reuse: bool = False  # give the last answer when it is less than an hour old
    fresh: bool = False  # skip the kept answer and ask again (Check again)


class HarvestCheck(BaseModel):
    name: str
    status: Literal["pass", "warn", "fail", "not_checked"]
    detail: str


class HarvestFact(BaseModel):
    label: str
    value: str


class HarvestPerson(BaseModel):
    name: str
    title: str
    company: str
    location: str


class HarvestField(BaseModel):
    label: str
    example: str | None  # copied from the page, so it proves the field is there


class HarvestRoute(BaseModel):
    """The best way to collect this source, and who does it."""

    title: str
    owner: str
    steps: list[str]
    link: str | None = None


class Alternative(BaseModel):
    """Suggested by the AI. `opens` says if we could open the link ourselves."""

    name: str
    url: str
    kind: Literal["official_file", "official_api", "similar_source"]
    why: str
    opens: bool
    already_collected: bool  # Draup has it today


class HarvestResult(BaseModel):
    """Can we collect this source, and how? "unknown" means we could not reach it, not that it is blocked."""

    url: str
    kind: Literal["file", "page"]
    result: Literal["easy", "medium", "blocked", "wrong_page", "unknown"]
    needs_approval: bool
    already_collected: bool = False  # Draup has this source today, so it is not new
    reason: str
    who: str | None = None
    people: list[HarvestPerson] = []
    fields: list[HarvestField] = []
    route: HarvestRoute | None = None
    alternatives: list[Alternative] = []
    similar_to: str | None = None
    read_by: Literal["ai", "rules"] = "rules"
    facts: list[HarvestFact]
    checks: list[HarvestCheck]
    checked_at: datetime
    saved_at: str | None = None  # when this answer was kept (page_cache); None for a fresh one


class HarvestExample(BaseModel):
    """A saved result, so a screen can be built and shown without the internet."""

    name: str
    invented: bool
    result: HarvestResult


class RecommendRequest(BaseModel):
    need: str = Field(min_length=2, max_length=200, examples=["Licensed electricians"])
    place: str = Field(default="", max_length=80, examples=["Texas"])
    fresh: bool = False  # skip the kept answer and ask again (Check again)


class RecommendedSource(BaseModel):
    """Found by the AI on the web. `access` is what happened when we opened the link."""

    name: str
    url: str
    kind: Literal["official_file", "official_api", "public_directory", "association", "data_vendor"]
    covers: str
    size: str
    fields: list[str]
    why: str
    watch_out: str
    access: Literal["opens", "needs_permission", "not_confirmed"]
    already_collected: bool


class Recommendation(BaseModel):
    need: str
    place: str
    understood: str
    sources: list[RecommendedSource]
    saved_at: str | None = None  # when this answer was kept (page_cache); None for a fresh one


class GapTotals(BaseModel):
    workforce: int
    profiles: int
    missing: int
    coverage_pct: float | None  # capped per family: profiles above one family's estimate don't fill another


class GapCountry(GapTotals):
    country: str


class GapCountries(BaseModel):
    """Step 0: every country with a workforce estimate, in name order, with its stored totals."""

    as_of: str
    frontline: bool
    countries: list[GapCountry]
    without_estimate: list[str]


class GapAnalysisRequest(BaseModel):
    country: str = Field(min_length=2, max_length=80, examples=["USA"])
    frontline: bool = True


class GapFamily(BaseModel):
    name: str
    occupation: str
    frontline: bool
    workforce: int
    profiles: int
    coverage_pct: float
    missing: int
    over_estimate: bool  # more profiles than the estimate: the estimate may be low or profiles over-tagged
    known_loaded: int
    known_leads: int
    known_dead: int


class GapAnalysis(BaseModel):
    """Step 0 for one country, from its stored file (app/gap_data/): no Trino at run time."""

    country: str
    source: Literal["stored", "saved"]  # the country's stored file (gap_data/); no file: the families, numbers 0
    as_of: str
    note: str
    frontline: bool
    totals: GapTotals
    families: list[GapFamily]  # largest gap first
    hidden: list[str]  # implausible estimates left out of the ranking
    no_family: int  # profiles in this country with no job family


class KnownSource(BaseModel):
    name: str
    url: str | None
    kind: Literal["loaded", "lead", "dead", "commercial", "not_people"]
    status: str
    state: str | None
    access: str | None


class GapFamilyDetail(BaseModel):
    """One family in one country, and the search it becomes in Find a source."""

    country: str
    family: str
    occupation: str
    frontline: bool
    definition: str
    workforce: int
    profiles: int
    coverage_pct: float
    missing: int
    over_estimate: bool
    rank: int
    of: int
    source: Literal["stored", "saved"]  # the country's stored file (gap_data/); no file: the families, numbers 0
    as_of: str
    known: list[KnownSource]
    look_first: list[str]
    roles: list[str]
    need: str  # goes in the search's "People" box
    place: str  # goes in its "Place" box


class AgentRunRequest(BaseModel):
    """Step 1: send the agent team to find sources for one family in one country. Every run is a deep
    dive: four scouts on different angles (government, industry, local lists, platforms)."""

    country: str = Field(min_length=2, max_length=80)
    family: str = Field(min_length=2, max_length=120)


class AgentEvidence(BaseModel):
    url: str
    quote: str  # at most 15 words


class AgentHarvest(BaseModel):
    verdict: str | None  # harvestable | harvestable with conditions | not harvestable
    download_url: str | None
    format: str | None
    pattern: str | None  # bulk file | API | crawl | request | partnership
    effort: str | None  # S | M | L
    conditions: list[str]


class AgentSource(BaseModel):
    """One source and what each agent found: scout (what it is), analyst (what is inside),
    team lead (the decision) and harvester (whether it can be collected)."""

    id: str
    name: str
    url: str | None
    publisher: str | None
    source_type: str | None
    region: str | None
    roles: list[str]
    access: str | None  # bulk file | API | browsable list | lookup only | paid | request | unknown
    why: str | None
    evidence: list[AgentEvidence]
    people_in_scope: str | None  # a number, or "unknown"
    records_basis: str | None
    legal: str | None  # usable | verify | restricted
    legal_basis: str | None
    new_people: str | None
    issues: list[str]
    decision: str  # shortlist | hold | needs_info | reject, or profiled / found when the team lead didn't decide
    score: int | None  # out of 100
    rationale: str | None
    gate_failed: str | None
    harvest: AgentHarvest | None


class AgentPartner(BaseModel):
    """A big holder of named workers with no lawful public route: a partnership to ask for."""

    name: str
    holder: str | None
    people: str | None
    why: str | None


class AgentResult(BaseModel):
    key: str
    country: str
    family: str
    deep: bool
    counts: dict[str, int]  # searches, candidates, rejected_on_sight, profiled, shortlisted, hold, rejected, harvestable
    sources: list[AgentSource]  # shortlisted first, then held, then the rest
    recommendation: str | None
    partners: list[AgentPartner]
    searches: list[str]
    rejected_on_sight: list[dict[str, str]]
    cost_usd: float | None
    finished: str | None
    saved: bool  # one of the saved 17 Dec runs, not a live one
    problems: list[str] = []  # agents that gave no usable answer; the run went on without them


class AgentCost(BaseModel):
    usd: float
    calls: int
    searches: int
    fetches: int


class AgentRun(BaseModel):
    """A run in the background. stage: starting, scouts, analyst, team lead, harvester, done or failed."""

    id: str
    country: str
    family: str
    deep: bool
    stage: str
    started: str
    finished: str | None
    error: str | None
    candidates: int | None
    cost: AgentCost
    result: AgentResult | None


class AgentExample(BaseModel):
    """A saved run: Chetan's from 17 Dec, or one of ours kept in the repo."""

    key: str
    country: str
    family: str
    deep: bool
    counts: dict[str, int]
    finished: str | None
    cost_usd: float | None


class ValueRequest(BaseModel):
    csv: str = Field(min_length=1, max_length=50_000_000)
    place: str
    source_name: str = Field(default="New source", max_length=300)  # as long as an approval's
    columns: dict[str, list[str]] | None = None  # source column -> our columns. Our rules decide when it is left out
    url: str = Field(default="", max_length=2000)  # the checked source. Its full file is used when we can read it


class ImpactRequest(BaseModel):
    csv: str = Field(min_length=1, max_length=50_000_000)
    columns: dict[str, list[str]]
    place: str | None = None  # found in the source when it is left out
    source_name: str = Field(default="New source", max_length=300)  # as long as an approval's
    url: str = Field(default="", max_length=2000)
    example: str | None = None


class ImpactGroup(BaseModel):
    label: str
    in_source: int
    in_draup: int | None  # None when we don't recognise the work
    job_family: str | None
    job_role: str | None
    blue_collar: bool


class ImpactField(BaseModel):
    """How many people have this detail, in Draup today and in the source."""

    label: str
    draup_pct: int
    source_pct: int
    effect: Literal["fills", "helps", "have", "none"]


class ImpactTotal(BaseModel):
    in_source: int
    in_draup: int


class ImpactArea(BaseModel):
    label: str
    people: int


class ImpactResult(BaseModel):
    """Draup before and after. `in_source` is the most it could add, because some people may be in Draup already."""

    source_name: str
    place: str
    place_guessed: bool
    basis: Literal["full", "file", "sample"]  # the source's whole file, the file that was added, or only a sample
    people: int
    groups: list[ImpactGroup]
    blue_collar: ImpactTotal | None
    fields: list[ImpactField]
    compared_with: list[str]
    areas: list[ImpactArea]
    level: Literal["high", "medium", "low"]
    reason: str
    left_out: list[dict[str, str | int]]
    draup_counted_at: datetime


class ValueGroup(BaseModel):
    label: str
    in_source: int
    in_draup: int | None
    new: int
    already: int
    unsure: int
    new_pct: int
    # What Draup calls this work, from the profiles it already has.
    job_family: str | None = None
    job_role: str | None = None


class ValueItem(BaseModel):
    label: str
    in_source: int
    new_pct: int


class ValueBreakdown(BaseModel):
    title: str
    items: list[ValueItem]
    others: int  # values that are not listed


class ValueCard(BaseModel):
    """One person from the sample, as a profile. Never holds contact details."""

    name: str
    title: str
    company: str
    location: str
    skills: list[str]
    education: str
    licence: str
    licence_number: str
    licence_expires: str
    job_family: str | None
    job_role: str | None


class ValueHave(BaseModel):
    """Of the people we likely have, how many already have this field."""

    label: str
    have: int
    of: int


class ValueResult(BaseModel):
    """new + already + unsure = compared. The true share of new people is between the two percentages."""

    source_name: str
    place: str
    total: int
    compared: int
    sampled: bool
    new: int
    already: int
    unsure: int
    new_low_pct: int
    new_high_pct: int
    value: Literal["high", "medium", "low"]
    reason: str
    groups: list[ValueGroup]
    breakdowns: list[ValueBreakdown] = []
    card: ValueCard | None = None
    have: list[ValueHave]
    fills: list[str]
    brings: list[str]
    missing: list[str]
    left_out: list[dict[str, str | int]]
    checked_at: datetime
    counts_hidden: bool = False  # Draup's own counts were taken out, so new, already and unsure are 0


class SampleRequest(BaseModel):
    url: str = Field(default="", max_length=2000)  # an address that was just checked
    example: str | None = None  # or the name of a saved example
    fresh: bool = False  # skip the kept answer and ask again (Check again)


class SampleColumn(BaseModel):
    name: str
    example: str | None  # the first value in the sample


class Sample(BaseModel):
    csv: str
    columns: list[SampleColumn] = []  # what goes to column mapping
    rows: int
    note: str
    invented: bool
    total: int | None = None  # rows in the whole source, when only the first ones are in csv
    total_estimated: bool = False
    saved_at: str | None = None  # when this answer was kept (page_cache); None for a fresh one


class PeopleRequest(BaseModel):
    """The sample and the approved mapping, as in ImpactRequest."""

    csv: str
    columns: dict[str, list[str]]
    url: str = ""
    example: str | None = None
    total: int | None = None
    total_estimated: bool = False
    stated: str = ""  # the "People" fact from the harvestability check
    fresh: bool = False  # skip the kept answer and ask again (Check again)


class PeopleShare(BaseModel):
    label: str
    people: int
    pct: int


class PeopleShares(BaseModel):
    items: list[PeopleShare]
    others: int  # more values that are not listed


class FieldShare(BaseModel):
    label: str
    pct: int  # of the source's people who have it


class PeopleResult(BaseModel):
    people: int | None
    about: bool
    at_least: bool
    note: str  # where the number comes from
    read: int  # people the shares are worked out from
    whole: bool  # every row was read
    counted: bool  # kinds and places are counted over the whole source
    kinds: PeopleShares
    places: PeopleShares
    fields: list[FieldShare]
    left_out: list[dict[str, str | int]]
    saved_at: str | None = None  # when this answer was kept (page_cache); None for a fresh one


class TicketRequest(BaseModel):
    approval: Approval
    about: list[str] = []  # lines that go above the mapping: link, who, how many, how to collect


class TicketResult(BaseModel):
    key: str | None  # None: `url` is Jira's form, filled in, and the person presses Create
    url: str


class CatalogueSource(BaseModel):
    """One source from the team's catalogue (mock_data/source_catalogue.csv), already researched.

    `url` is the first link in `where` that can be opened, or "" when it names no single site.
    `tone` sums up `verdict` for colouring: green, amber, red, or untested.
    """

    id: str
    section: str
    name: str
    where: str
    links: list[str]
    url: str
    primacy: str
    who_enters_it: str
    gives: str
    why_add_it: str
    platform_benefit: str
    access: str
    verdict: str
    tone: Literal["green", "amber", "red", "untested"]
    note: str
    priority: str
    top: int | None = None  # 1 is shown first in its group
