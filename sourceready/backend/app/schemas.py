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


class ColumnMapping(BaseModel):
    source_column: str
    decision: Literal["map", "skip", "review"]
    targets: list[str]
    confidence: Literal["high", "medium", "none"]
    reason: str
    how: str
    warnings: list[str]
    fill_pct: float
    distinct: int
    examples: list[str]


class MappingResult(BaseModel):
    source_type: str
    rows_checked: int
    columns: list[ColumnMapping]
    missing_core: list[str]
    unique_key: list[str]
    warnings: list[str]
    needs_ai: list[str]
    summary: dict[str, int]
    method: Literal["ai", "rules"]
    method_note: str
    draft_code: str


class Target(BaseModel):
    id: str
    label: str
    core: bool


class ApprovedColumn(BaseModel):
    """What the product manager decided. No targets means the column is not needed."""

    source_column: str
    targets: list[str]
    how: str = ""
    warnings: list[str] = []


class Approval(BaseModel):
    source_name: str = Field(min_length=1, max_length=120)
    source_type: str = "profile"
    rows_checked: int
    columns: list[ApprovedColumn]
    warnings: list[str] = []


class ApprovalResult(BaseModel):
    ticket_text: str


class HarvestRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2000, examples=["https://www.tdlr.texas.gov/dbproduction2/ltlicfile.csv"])


class HarvestCheck(BaseModel):
    name: str
    status: Literal["pass", "warn", "fail", "not_checked"]
    detail: str


class HarvestFact(BaseModel):
    label: str
    value: str


class HarvestResult(BaseModel):
    """Can we collect this source? "unknown" means we could not reach it, not that it is blocked."""

    url: str
    kind: Literal["file", "page"]
    result: Literal["easy", "medium", "blocked", "unknown"]
    needs_approval: bool
    already_collected: bool = False  # Draup has this source today, so it is not new
    reason: str
    facts: list[HarvestFact]
    checks: list[HarvestCheck]
    checked_at: datetime


class HarvestExample(BaseModel):
    """A saved result, so a screen can be built and shown without the internet."""

    name: str
    invented: bool
    result: HarvestResult
