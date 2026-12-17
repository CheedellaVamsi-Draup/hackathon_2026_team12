"""Loads the DPD target columns from config/dpd_columns.yaml."""

from functools import lru_cache
from pathlib import Path

import yaml

CATALOG_PATH = Path(__file__).resolve().parent.parent / "config" / "dpd_columns.yaml"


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
