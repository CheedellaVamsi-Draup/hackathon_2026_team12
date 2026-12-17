"""Settings for the agent team (from Chetan's sourceready/config.py). Each can be changed with an environment variable."""

import os


def _env(name: str, default):
    return os.environ.get(name, default)


# The team lead uses the stronger model because it makes the decisions.
MODEL_SCOUT = _env("SR_MODEL_SCOUT", "claude-sonnet-5-5")
MODEL_ANALYST = _env("SR_MODEL_ANALYST", "claude-sonnet-5-5")
MODEL_LEAD = _env("SR_MODEL_LEAD", "claude-opus-5-5")
MODEL_HARVESTER = _env("SR_MODEL_HARVESTER", "claude-sonnet-5-5")
MODEL_REPAIR = _env("SR_MODEL_REPAIR", "claude-sonnet-5-5")  # only to fix a reply that is not valid JSON

# Per agent call; max_uses on the web tools enforces them.
BUDGET = {
    "scout": {"search": int(_env("SR_SCOUT_SEARCHES", 12)), "fetch": int(_env("SR_SCOUT_FETCHES", 10))},
    "analyst": {"search": int(_env("SR_ANALYST_SEARCHES", 4)), "fetch": int(_env("SR_ANALYST_FETCHES", 16))},
    "lead": {"search": int(_env("SR_LEAD_SEARCHES", 2)), "fetch": int(_env("SR_LEAD_FETCHES", 10))},
    "harvester": {"search": int(_env("SR_HARVEST_SEARCHES", 3)), "fetch": int(_env("SR_HARVEST_FETCHES", 12))},
}
MAX_TOKENS = {"scout": 16000, "analyst": 24000, "lead": 32000, "harvester": 16000}
ANALYST_CHUNK = int(_env("SR_ANALYST_CHUNK", 8))  # candidates per analyst call; more are split and run in parallel
MAX_PARALLEL = int(_env("SR_MAX_PARALLEL", 4))
FETCH_MAX_CONTENT_TOKENS = int(_env("SR_FETCH_MAX_TOKENS", 30000))  # cap on one fetched page, to control cost
WEB_SEARCH_TOOL, WEB_FETCH_TOOL = "web_search_20250305", "web_fetch_20250910"
TIMEOUT = 900  # seconds for one agent call; a long search turn can take minutes

# USD per million input / output tokens, and per search (Dec 2026 list prices), for the cost line.
PRICE = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0)}
PRICE_PER_SEARCH = 0.01
