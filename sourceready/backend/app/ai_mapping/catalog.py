"""Loads the DPD target columns from dpd_columns.yaml, plus the few columns of our own rules
that DPD has no column for (extra_columns), so the AI can choose those too."""

from functools import lru_cache
from pathlib import Path

import yaml

from ..mapping.engine import load_targets

CATALOG_PATH = Path(__file__).with_name("dpd_columns.yaml")
# The same column under the name our rules already use (DPD name -> our id).
OUR_ID = {
    "publicLink": "linkedin_url",
    "mvp_company_name": "currentPositions.companyName",
    "primary_specialties": "specialty",
    "education.schoolName": "education.university",
    "education.degree_name": "education.degree",
    "education.endDateYear": "education.endDate",
    "education.i18nEndDate": "education.endDate",
    "certification.i18nStartDate": "certification.startDate",
    "certification.i18nEndDate": "certification.endDate",
}


@lru_cache(maxsize=1)
def load_catalog(path: str = str(CATALOG_PATH)) -> dict:
    with open(path) as f:
        catalog = yaml.safe_load(f)
    if not isinstance(catalog.get("columns"), dict) or not catalog["columns"]:
        raise ValueError(f"{path} has no columns")
    return catalog


def target_columns() -> dict:
    """DPD column name -> its definition."""
    return load_catalog()["columns"]


def struct_fields(column: str) -> dict:
    """The directly-mapped fields of a struct or array<struct> column ({} for others)."""
    return target_columns().get(column, {}).get("fields") or {}


@lru_cache(maxsize=1)
def extra_columns() -> dict:
    """Our rules' columns that DPD has no column for (ZIP code today), described like DPD
    columns. They are not DPD columns: we keep them to fill one later (a ZIP feeds location)."""
    dpd = set()
    for column, spec in target_columns().items():
        dpd |= {column, *(f"{column}.{f}" for f in spec.get("fields") or {})}
    ours = {OUR_ID.get(name, name) for name in dpd}
    return {
        t["id"]: {"type": "string", "description": f"{t['label']}. {t.get('how', '')}".strip()}
        for t in load_targets("profile")["targets"] if t["id"] not in ours
    }


def choosable_columns() -> dict:
    """Every column the AI may map to: the DPD columns, then our extra columns."""
    return target_columns() | extra_columns()
