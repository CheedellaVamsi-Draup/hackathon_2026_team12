"""FastAPI backend. Every route lives under /api so the Vite dev server can proxy it.

Endpoints serve mock JSON from app/mock_data/ until the real source (Trino, an
LLM call, ...) is wired in. Swap the body of a route; keep its response model.
"""

import csv
import hashlib
import json
import time
from functools import cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from . import page_cache
from .ai_mapping.adapter import all_targets, map_with_ai_or_rules
from .discover import gaps
from .discover.catalogue import catalogue
from .discover.agents import runs as agent_runs
from .discover.recommend import NoAI, recommend
from .harvest.check import check_source
from .harvest.sample import NoSample, counted, sample_columns, take, was_checked, whole_file
from .mapping import approval, jira
from .mapping.profiler import Table, read_sample, read_table
from .value.compare import PLACES, compare
from .value.draup import NotConnected
from .value.impact import NEEDED, impact
from .value.people import describe
from .value.summary import load
from .schemas import (
    Approval,
    ApprovalResult,
    Company,
    CompanyList,
    AgentExample,
    AgentResult,
    AgentRun,
    AgentRunRequest,
    CatalogueSource,
    GapAnalysis,
    GapAnalysisRequest,
    GapCountries,
    GapFamilyDetail,
    HarvestExample,
    HarvestRequest,
    HarvestResult,
    ImpactRequest,
    ImpactResult,
    MappingResult,
    PeopleRequest,
    PeopleResult,
    Recommendation,
    RecommendRequest,
    Sample,
    SampleRequest,
    Target,
    TicketRequest,
    TicketResult,
    ValueRequest,
    ValueResult,
)

MOCK_DIR = Path(__file__).parent / "mock_data"
SAMPLE_DIR = Path(__file__).parent / "samples"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024

app = FastAPI(title="SourceReady API")
# Lets a page running on any local port call the API directly.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@cache
def _mock(name: str):
    return json.loads((MOCK_DIR / f"{name}.json").read_text())


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/companies", response_model=CompanyList)
def list_companies(q: str = "") -> CompanyList:
    companies = [Company(**c) for c in _mock("companies")]
    if q:
        companies = [c for c in companies if q.lower() in c.name.lower()]
    return CompanyList(items=companies, total=len(companies))


@app.get("/api/companies/{company_id}", response_model=Company)
def get_company(company_id: str) -> Company:
    for c in _mock("companies"):
        if c["id"] == company_id:
            return Company(**c)
    raise HTTPException(status_code=404, detail="Company not found")


def _map(text: str, source_type: str, source_name: str) -> MappingResult:
    if source_type != "profile":
        raise HTTPException(status_code=422, detail="Only profile sources can be mapped.")
    try:
        # The mapping looks at the first 30 rows with values (profiler.read_sample).
        return MappingResult(**map_with_ai_or_rules(read_sample(text), source_name))
    except (ValueError, csv.Error) as exc:  # csv.Error: a file that is not valid CSV
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/mapping/sample", response_model=MappingResult)
def map_sample() -> MappingResult:
    """The Texas licence layout with invented people, so the page works without a file."""
    return _map((SAMPLE_DIR / "tdlr_sample.csv").read_text(), "profile", "Texas licences")


@app.post("/api/mapping", response_model=MappingResult)
async def map_source(request: Request, source_type: str = "profile", source_name: str = "new source", fresh: bool = False) -> MappingResult:
    """Send the CSV itself as the request body. The same file is answered from the kept mapping unless
    fresh=true (Map again); kept on this machine only, since it shows the file's values (page_cache)."""
    body = await request.body()
    if len(body) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Send a sample of up to 50 MB.")
    # utf-8-sig drops a byte-order mark, which would otherwise stick to the first column's name.
    text = body.decode("utf-8-sig", errors="replace")
    k = page_cache.key(hashlib.sha256(text.encode("utf-8")).hexdigest(), source_type, source_name)
    kept = None if fresh else page_cache.get("mapping", k)
    if kept:
        return MappingResult(**kept["value"] | {"saved_at": kept["saved_at"]})
    # The AI call takes a while, so it must not hold up other requests.
    result = await run_in_threadpool(_map, text, source_type, source_name[:120])
    page_cache.put("mapping", k, result.model_dump(mode="json"), about=source_name)
    return result


@app.get("/api/mapping/targets", response_model=list[Target])
def list_targets() -> list[Target]:
    """Our columns, for the dashboard's "Goes to" list."""
    return [Target(**t) for t in all_targets()]


@app.post("/api/mapping/approve", response_model=ApprovalResult)
def approve_mapping(body: Approval) -> ApprovalResult:
    try:
        approval.ticket_text(body)  # refuses a column that is not ours
    except (ValueError, csv.Error) as exc:  # csv.Error: a file that is not valid CSV
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    approval.save(body)
    return ApprovalResult()


@app.post("/api/ticket", response_model=TicketResult)
def create_ticket(body: TicketRequest) -> TicketResult:
    """Creates the Jira ticket for the engineers who will load the source."""
    try:
        return TicketResult(**jira.create(approval.ticket_title(body.approval), approval.ticket_text(body.approval, body.about)))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except jira.TicketProblem as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/people", response_model=PeopleResult)
def people_in_source(body: PeopleRequest) -> PeopleResult:
    """How many people would we add, and who are they? Counts the whole source when it can be read.
    The same question is answered from the kept count, on this machine only (page_cache)."""
    k = page_cache.key(body.model_dump(mode="json", exclude={"fresh"}))
    kept = None if body.fresh else page_cache.get("people", k)
    if kept:
        return PeopleResult(**kept["value"] | {"saved_at": kept["saved_at"]})
    result = _people(body)
    page_cache.put("people", k, result.model_dump(mode="json"), about=body.url or body.example or "a file")
    return result


def _people(body: PeopleRequest) -> PeopleResult:
    try:
        if body.example == "Texas licences":
            # The sample is invented, but the full file was counted before.
            full, seen = value_example(), describe(read_table(body.csv), body.columns, False)
            groups, total = sorted(full.groups, key=lambda g: (g.label == "Other", -g.in_source)), sum(g.in_source for g in full.groups)
            items = [{"label": g.label, "people": g.in_source, "pct": round(100 * g.in_source / total)} for g in groups]
            return PeopleResult(**seen | {"people": total, "read": total, "whole": True, "counted": True, "note": "Counted in the whole file.", "kinds": {"items": items, "others": 0},
                                          "places": {"items": [], "others": 0}, "left_out": []})
        if body.url and body.total and not body.total_estimated:
            # The source told us how many rows it has, so there is no need to download them all.
            found = describe(read_table(body.csv), body.columns, False, body.total, count_by=lambda column: counted(body.url, column))
            return PeopleResult(**found)
        table, basis = _people_file(body.url, body.csv, body.columns)
        return PeopleResult(**describe(table, body.columns, basis == "full", body.total, body.total_estimated, body.stated))
    except (ValueError, csv.Error) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


CHECKED: dict[str, tuple[float, HarvestResult]] = {}  # so the dashboard can show what the Chrome extension just checked


@app.post("/api/harvestability", response_model=HarvestResult)
def check_harvestability(body: HarvestRequest) -> HarvestResult:
    """Can we collect this source? Opens the link now, so it can take up to a minute."""
    url = body.url.strip()
    # The same link is answered from the kept check until someone asks to check again (page_cache).
    k = page_cache.key(url)
    kept = None if body.fresh else page_cache.get("harvest", k)
    if kept:
        return HarvestResult(**kept["value"] | {"saved_at": kept["saved_at"]})
    if body.reuse and url in CHECKED and time.time() - CHECKED[url][0] < 3600:
        return CHECKED[url][1]
    try:
        result = HarvestResult(**check_source(url))
        CHECKED[url] = (time.time(), result)
        data = result.model_dump(mode="json")
        # Full on this machine; in git without the example people the page showed.
        if result.result != "unknown":  # a site that didn't answer may answer next time
            page_cache.put("harvest", k, data, shared=data | {"people": []}, about=url)
        return result
    except (ValueError, csv.Error) as exc:  # csv.Error: a file that is not valid CSV
        raise HTTPException(status_code=422, detail=str(exc)) from exc


SAMPLES = {"Texas licences": "tdlr_sample.csv", "Public directory": "public_directory_sample.csv"}


@app.post("/api/harvestability/sample", response_model=Sample)
def harvestability_sample(body: SampleRequest) -> Sample:
    """Rows from a source that was just checked, so the next steps use the same data."""
    if body.example:
        # Saved examples use invented people in the source's own layout.
        if body.example not in SAMPLES:
            raise HTTPException(status_code=422, detail="This saved example has no sample.")
        text = (SAMPLE_DIR / SAMPLES[body.example]).read_text()
        return Sample(csv=text, columns=sample_columns(text), rows=len(text.splitlines()) - 1, note="Invented people in the source's own layout.", invented=True)
    # Real people's rows: kept on this machine only, never in git (page_cache).
    k = page_cache.key(body.url.strip())
    kept = None if body.fresh else page_cache.get("sample", k)
    if kept:
        return Sample(**kept["value"] | {"saved_at": kept["saved_at"]})
    try:
        if not was_checked(body.url):  # the server forgets its checks when it restarts
            check_source(body.url)
        taken = take(body.url)
        sample = Sample(**taken, columns=sample_columns(taken["csv"]), invented=False)
        page_cache.put("sample", k, sample.model_dump(mode="json"), about=body.url)
        return sample
    except NoSample as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/harvestability/examples", response_model=list[HarvestExample])
def harvestability_examples() -> list[HarvestExample]:
    """Saved results that need no internet."""
    return [HarvestExample(**e) for e in _mock("harvestability")]


@app.post("/api/recommend", response_model=Recommendation)
def recommend_sources(body: RecommendRequest) -> Recommendation:
    """Which sources could give us these people? Searches the web, so it takes about half a minute."""
    # Found sources hold no person's details, so they are kept in git and every machine reuses them.
    k = page_cache.key(body.need.strip().lower(), body.place.strip().lower())
    kept = None if body.fresh else page_cache.get("recommend", k)
    if kept:
        return Recommendation(**kept["value"] | {"saved_at": kept["saved_at"]})
    try:
        result = Recommendation(**recommend(body.need.strip(), body.place.strip()))
        data = result.model_dump(mode="json")
        page_cache.put("recommend", k, data, shared=data, about=f"{body.need} | {body.place}")
        return result
    except NoAI as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/gaps/countries", response_model=GapCountries)
def gap_countries(frontline: bool = True) -> GapCountries:
    """Step 0: the countries with a workforce estimate, ranked by people missing in the saved figures."""
    return GapCountries(**gaps.countries(frontline))


@app.post("/api/gaps/analyse", response_model=GapAnalysis)
def gap_analysis(body: GapAnalysisRequest) -> GapAnalysis:
    """Step 0 for one country: asks Trino live (a minute or two), or gives the saved figures."""
    try:
        return GapAnalysis(**gaps.country_view(body.country, body.frontline))
    except gaps.UnknownCountry as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/gaps/family", response_model=GapFamilyDetail)
def gap_family(country: str, family: str) -> GapFamilyDetail:
    """One family: its numbers, the sources we already know, and the search it becomes."""
    try:
        return GapFamilyDetail(**gaps.family_view(country, family))
    except (gaps.UnknownCountry, gaps.UnknownFamily) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/agents/runs", response_model=AgentRun)
def agent_run_start(body: AgentRunRequest) -> AgentRun:
    """Step 1: starts the agent team (a deep dive, four scouts) on one family in one country. Runs in the background."""
    try:
        return AgentRun(**agent_runs.start(body.country, body.family))
    except (gaps.UnknownCountry, gaps.UnknownFamily) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/agents/runs/{run_id}", response_model=AgentRun)
def agent_run_get(run_id: str) -> AgentRun:
    """How a run is going (stage, cost so far), and its result once done."""
    state = agent_runs.get(run_id)
    if state is None:
        raise HTTPException(status_code=404, detail="This run is no longer on the server (it restarted, and runs in progress are kept in memory). Start a new one.")
    return AgentRun(**state)


@app.get("/api/agents/examples", response_model=list[AgentExample])
def agent_examples() -> list[AgentExample]:
    """The saved agent runs from 17 Dec 2026, which need no AI call."""
    return [AgentExample(**e) for e in agent_runs.examples()]


@app.get("/api/agents/examples/{key}", response_model=AgentResult)
def agent_example(key: str) -> AgentResult:
    result = agent_runs.example(key)
    if result is None:
        raise HTTPException(status_code=404, detail="No such saved run.")
    return AgentResult(**result)


@app.get("/api/catalogue", response_model=list[CatalogueSource])
def source_catalogue() -> list[CatalogueSource]:
    """The team's researched sources, grouped by section, for choosing one in step 1."""
    return catalogue()


@app.get("/api/recommend/examples", response_model=list[Recommendation])
def recommend_examples() -> list[Recommendation]:
    """Saved answers that need no internet."""
    return [Recommendation(**e) for e in _mock("recommendations")]


@app.get("/api/value/places")
def value_places() -> list[str]:
    return PLACES


def _people_file(url: str, csv: str, columns: dict[str, list[str]] | None) -> tuple[Table, str]:
    """The source's whole file when we can read it, else the rows we have."""
    whole = whole_file(url, [c for c, targets in columns.items() if NEEDED & set(targets)]) if url and columns else None
    return (read_table(whole, max_rows=3_000_000), "full") if whole else (read_table(csv), "sample" if url else "file")


@app.post("/api/impact", response_model=ImpactResult)
def impact_analysis(body: ImpactRequest) -> ImpactResult:
    """How would Draup change? Counts the full source against Draup's stored summary, in seconds."""
    try:
        summary = load()
        if body.example == "Texas licences":
            # The sample is invented, but the full file was counted before.
            full = value_example()
            return ImpactResult(**impact(read_table(body.csv), full.place, body.source_name, body.columns, summary, "full", [g.model_dump() for g in full.groups]))
        table, basis = _people_file(body.url, body.csv, body.columns)
        return ImpactResult(**impact(table, body.place, body.source_name, body.columns, summary, basis, url=body.url))
    except (ValueError, csv.Error) as exc:  # csv.Error: a file that is not valid CSV
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except NotConnected as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/value", response_model=ValueResult)
def value_addition(body: ValueRequest) -> ValueResult:
    """Who is new? Looks up to 2,000 people from the source up by name, which takes 1 to 3 minutes."""
    try:
        return ValueResult(**compare(_people_file(body.url, body.csv, body.columns)[0], body.place, body.source_name, body.columns))
    except (ValueError, csv.Error) as exc:  # csv.Error: a file that is not valid CSV
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except NotConnected as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail="Draup's data did not answer. Try again in a minute.") from exc


@app.get("/api/value/example", response_model=ValueResult)
def value_example() -> ValueResult:
    """The full Texas licence file, compared once. Needs no connection.

    The repo's copy has no Draup counts. The full one is shared inside Draup as backend/data/value_texas.json.
    """
    full = Path(__file__).parents[1] / "data" / "value_texas.json"
    if full.exists():
        return ValueResult.model_validate_json(full.read_text())
    return ValueResult(**_mock("value_texas"))
