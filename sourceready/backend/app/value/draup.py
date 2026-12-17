"""Read-only questions to Draup's own profiles, through the Trino tunnel (`make trino`)."""

import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from functools import lru_cache

LIMIT = 420  # seconds
log = logging.getLogger(__name__)


class NotConnected(Exception):
    """Draup's data can't be reached from this computer."""


def table() -> str:
    name = os.environ.get("DRAUP_PROFILES_TABLE", "")
    if not name or not name.replace(".", "").replace("_", "").isalnum():
        raise NotConnected("DRAUP_PROFILES_TABLE is missing in backend/.env.")
    return name


@lru_cache(maxsize=64)
def query(sql: str) -> list[list]:
    """Remembers answers until the backend restarts, so the same question is asked once. Tries again when a Trino machine restarts in the middle, which is common and harmless."""
    for attempt in range(4):
        try:
            return _run(sql)
        except RuntimeError as exc:
            if attempt == 3 or not re.search(r"initializing|communicate with|Error fetching|too many requests", str(exc), re.I):
                raise
            log.info("Trino restarted, trying again")
            time.sleep(10)


def _next(address: str) -> dict:
    """The next part of an answer. Asking again for the same part is safe, so a short hiccup is ignored."""
    for attempt in range(6):
        try:
            return json.load(urllib.request.urlopen(address, timeout=60))
        except (urllib.error.URLError, OSError):
            if attempt == 5:
                raise
            time.sleep(3)


def _run(sql: str) -> list[list]:
    home = os.environ.get("TRINO_URL", "http://localhost:5439").rstrip("/")
    request = urllib.request.Request(home + "/v1/statement", sql.encode(), {"X-Trino-User": "sourceready", "X-Trino-Source": "sourceready"})
    rows, end = [], time.monotonic() + LIMIT
    try:
        answer = json.load(urllib.request.urlopen(request, timeout=120))
        while True:
            if "error" in answer:
                raise RuntimeError(answer["error"]["message"][:200])
            rows += answer.get("data", [])
            if "nextUri" not in answer:
                return rows
            address = home + answer["nextUri"][answer["nextUri"].index("/v1/"):]
            if time.monotonic() > end:
                urllib.request.urlopen(urllib.request.Request(address, method="DELETE"), timeout=10)
                raise RuntimeError("It took too long.")
            time.sleep(0.5)
            answer = _next(address)
    except (urllib.error.URLError, OSError) as exc:
        raise NotConnected("The connection to Draup's data is not open. Run `make trino` in a terminal.") from exc
