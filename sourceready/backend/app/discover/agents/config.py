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

# No search or page budget: the agents search and read as much as they need (hackathon choice, 17 Dec).
# The one limit left is Claude's own: a request may hold at most 1,000,000 tokens. An agent whose
# conversation nears it stops reading and answers from what it found (llm.ClaudeClient.run), so a
# run never fails on it. FINISH_AT is that point, as an estimate of the next request's size.
CLAUDE_MAX_TOKENS = 1_000_000
FINISH_AT = int(_env("SR_FINISH_AT", 800_000))
MAX_TOKENS = {"scout": 32000, "analyst": 48000, "lead": 64000, "harvester": 32000}  # room for a long answer
MAX_CONTINUES = 4  # a reply cut off at MAX_TOKENS is continued at most this often, so a runaway reply can't loop
ANALYST_CHUNK = int(_env("SR_ANALYST_CHUNK", 8))  # candidates per analyst call; more are split and run in parallel
MAX_PARALLEL = int(_env("SR_MAX_PARALLEL", 4))
# One page. At 100K, two Australia scouts read about ten big pages inside a single request and passed
# Claude's 1M there (1.53M, 1.59M), where FINISH_AT, which checks between requests, can't see. At 30K a
# request stays well under 1M; how many pages an agent reads in all is still not limited.
FETCH_MAX_CONTENT_TOKENS = int(_env("SR_FETCH_MAX_TOKENS", 30_000))
WEB_SEARCH_TOOL, WEB_FETCH_TOOL = "web_search_20250305", "web_fetch_20250910"
TIMEOUT = 900  # seconds for one agent call; a long search turn can take minutes

# USD per million input / output tokens, and per search (Dec 2026 list prices), for the cost line.
PRICE = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0)}
PRICE_PER_SEARCH = 0.01
