"""Profile sources Draup already collects, so the check doesn't call them blocked.

Taken from the harvester and the DPD source DAGs (December 2026). Add a line when a source goes live.
"""

import re
from urllib.parse import urlsplit

# site pattern, path pattern, name, how we collect it, how often it is loaded
SOURCES = [
    (r"(^|\.)doximity\.com$", "", "Doximity", "Our harvester", "Weekly"),
    (r"^scholar\.google\.[a-z.]+$", "", "Google Scholar", "Our harvester", "Weekly"),
    (r"(^|\.)healthgrades\.com$", "", "Healthgrades", "Our harvester", "Weekly"),
    (r"^data\.cms\.gov$", "mj5m-pzi6", "CMS doctors and clinicians", "File download", "Monthly"),
]


def names() -> list[str]:
    return [s[2] for s in SOURCES]


def find(url: str) -> dict | None:
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    for site, path, name, how, often in SOURCES:
        if re.search(site, host) and path in parts.path:
            return {"name": name, "how": how, "often": often}
    return None


def apply(result: dict, url: str) -> dict:
    """We can collect it, because we do. What the site said stays visible as a warning."""
    source = find(url)
    if not source:
        return result | {"already_collected": False}
    checks = [c | {"status": "warn"} if c["status"] == "fail" else c for c in result["checks"]]
    for c in checks:
        if c["status"] == "warn" and c["name"] == "Allowed by robots.txt":
            c["detail"] += " Ask the harvester team how this was approved."
        elif c["detail"] == "Not checked, because bots are not allowed.":
            c["detail"] = "Not checked here. Our quick check follows robots.txt."
    verb = "harvests" if source["how"] == "Our harvester" else "downloads"
    return result | {
        "result": "easy",
        "already_collected": True,
        "reason": f"Yes. Draup already {verb} {source['name']}, so this is not a new source.",
        "facts": [{"label": "How we collect it", "value": source["how"]}, {"label": "Loaded", "value": source["often"]}],
        "checks": checks,
        "alternatives": [],
        "similar_to": None,
        "route": {
            "title": "Use what we already have",
            "owner": "Big data team",
            "steps": [f"Check the {source['name']} profiles already in Draup.",
                      "If a field is missing, ask the big data team to add it. No new source is needed."],
        },
    }
