"""Public data portals whose dataset page hides a plain file address.

Socrata runs most US state portals (data.wa.gov, data.ny.gov). data.gouv.fr is France's. Both publish these addresses for programs to use.
"""

import json
import re
from urllib.parse import parse_qs, quote, urlsplit

ALL = 5_000_000
DATASET = re.compile(r"^/(?:d|resource|api/views|api/v3/views|[^/]+/[^/]+)/([a-z0-9]{4}-[a-z0-9]{4})(?=[/.]|$)")


def is_socrata(url: str) -> bool:
    return bool(re.match(r"/resource/[a-z0-9]{4}-[a-z0-9]{4}\.csv$", urlsplit(url).path))


def french_file(url: str) -> str | None:
    parts = urlsplit(url)
    resource = parse_qs(parts.query).get("resource_id", [""])[0]
    return f"https://www.data.gouv.fr/api/1/datasets/r/{resource}" if (parts.hostname or "").endswith("data.gouv.fr") and re.fullmatch(r"[0-9a-f-]{36}", resource) else None


def french_rows(address: str) -> str | None:
    """The portal closes its file links to bots, and offers this API for programs instead."""
    found = re.search(r"data\.gouv\.fr/api/1/datasets/r/([0-9a-f-]{36})$", address)
    return f"https://tabular-api.data.gouv.fr/api/resources/{found[1]}/data/?page_size=50" if found else None


def socrata_file(site, url: str):
    """(address of the whole file, page with its first row, number of rows), or None when this isn't such a portal."""
    from .check import Unreachable

    parts = urlsplit(url)
    found = DATASET.match(parts.path)
    if not found:
        return None
    base = f"{parts.scheme}://{parts.netloc}/resource/{found[1]}"
    try:
        if site.blocked_by(base + ".csv"):
            return None
        first = site.open(base + ".csv?$limit=1")
        if first.status != 200 or "csv" not in first.headers.get("content-type", ""):
            return None
        try:
            rows = int(next(iter(json.loads(site.open(base + ".json?$select=count(*)").html)[0].values())))
        except (ValueError, LookupError, TypeError, Unreachable):
            rows = None
        return f"{base}.csv?$limit={ALL}", first, rows
    except (Unreachable, PermissionError):
        return None


def count_by(url: str, column: str) -> str:
    """Asks the portal for the number of rows per value of a column, the most common first."""
    base = url.split(".csv", 1)[0]
    return f"{base}.json?$select={quote(column)},count(*) as n&$group={quote(column)}&$order=n DESC&$limit=5000".replace(" ", "%20")


def only(url: str, columns: list[str]) -> str:
    """The same file with fewer columns, so millions of rows stay small."""
    return url + "&$select=" + quote(",".join(columns), safe=",") if is_socrata(url) else url
