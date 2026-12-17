"""Every slow or paid answer is kept on disk and given again for the same question, until someone asks
for a fresh one (Check again, Map again). A restart forgets nothing.

Two places, because real people's data stays out of git:
- LOCAL (backend/data/page_cache/, not in git): the full answer, on this machine.
- SHARED (app/page_cache/, in git): only what holds no person's details (found sources, or a Collection
  check with its example people removed), so a teammate's machine has it too.
An answer is looked for here first, then there.
"""

import hashlib
import json
import logging
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)
LOCAL = Path(__file__).parents[1] / "data" / "page_cache"
SHARED = Path(__file__).parent / "page_cache"


def key(*parts) -> str:
    """A short, stable name for a question: the same parts always give the same key."""
    text = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


def get(kind: str, k: str) -> dict | None:
    """The kept answer and when it was saved: {"value": ..., "saved_at": "2026-12-17 21:40"}, or None."""
    for folder in (LOCAL, SHARED):
        path = folder / kind / f"{k}.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                log.warning("A kept answer could not be read: %s", path)
    return None


def put(kind: str, k: str, value: dict, shared: dict | None = None, about: str = "") -> str:
    """Keeps the full answer on this machine, and `shared` (what holds no person's details) in git.
    Returns when it was saved."""
    saved_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    for folder, data in ((LOCAL, value), (SHARED, shared)):
        if data is None:
            continue
        path = folder / kind / f"{k}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"about": about, "saved_at": saved_at, "value": data}, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    return saved_at
