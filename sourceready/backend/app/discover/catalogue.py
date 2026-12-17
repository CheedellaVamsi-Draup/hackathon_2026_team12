"""The team's catalogue of known talent-data sources, read from mock_data/source_catalogue.csv.

Replace the CSV to update the catalogue; the columns are the ones the team's research sheet uses.
"""

import csv
import re
from functools import cache
from pathlib import Path

from ..schemas import CatalogueSource

CSV_PATH = Path(__file__).parent.parent / "mock_data" / "source_catalogue.csv"

# A bare host with an optional path, such as osha.gov/Establishment-Specific-Injury-and-Illness-Data.
_LINK = re.compile(r"(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})(/[^\s<;,]*)?", re.IGNORECASE)


def _links(where: str) -> list[str]:
    """Every site named in `where`, as an https link. A path with spaces or placeholders keeps only the host."""
    found = []
    for piece in where.split(";"):
        piece = piece.strip()
        match = _LINK.match(piece)
        if not match:
            continue
        host, path = match.group(1), match.group(2) or ""
        if match.end() < len(piece):  # the path went on past what a link can hold
            path = ""
        found.append(f"https://{host}{path}")
    return found


def _tone(verdict: str) -> str:
    first = verdict.strip().lower()
    for tone in ("green", "amber", "red"):
        if first.startswith(tone):
            return tone
    return "untested"


@cache
def catalogue() -> list[CatalogueSource]:
    with CSV_PATH.open(newline="", encoding="utf-8-sig") as file:
        rows = [r for r in csv.DictReader(file) if (r.get("id") or "").strip()]
    sources = []
    for r in rows:
        links = _links(r["where"])
        sources.append(
            CatalogueSource(
                id=r["id"].strip(),
                section=r["section"].strip(),
                name=r["source"].strip(),
                where=r["where"].strip(),
                links=links,
                url=links[0] if links else "",
                primacy=r["primacy"].strip(),
                who_enters_it=r["who_enters_it"].strip(),
                gives=r["what_it_gives"].strip(),
                why_add_it=r["why_add_it"].strip(),
                platform_benefit=r["platform_benefit"].strip(),
                access=r["predicted_access"].strip(),
                verdict=r["harvest_verdict"].strip(),
                tone=_tone(r["harvest_verdict"]),
                note=r["harvest_note"].strip(),
                priority=r["priority"].strip(),
                top=int(r["top"]) if (r.get("top") or "").strip() else None,
            )
        )
    return sources
