"""JEV, TypeSafe's decision model: it answers typed questions about a piece of text with numbers.

  noul    the probability of yes                    {"noul": 0.92}
  choice  one of the options given, with confidence {"choice": "x", "confidence": 0.85,
                                                     "probabilities": {"x": 0.89, ...}}

Called over HTTP, as draup_llm_manager's TypeSafeClient does (POST /v1/systemone, Bearer key).
The key is the "typesafe" entry of the same SSM parameter Claude's key comes from.
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Callable

import httpx
import yaml

from .llm_mapper import api_key

API = "https://api.typesafe.ai/v1/systemone"
CONFIG = Path(__file__).with_name("ladder.yaml")
_client = threading.local()


def config() -> dict:
    """ladder.yaml, read on every mapping so a change applies at once."""
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _key() -> str:
    return api_key("typesafe")


def ask(state: str, questions: dict, model: str = "jev-latest", timeout: float = 30) -> dict:
    """One JEV call. Returns {"model", "answers": {name: {...}}}. Raises on any failure."""
    client = getattr(_client, "http", None)
    if client is None:
        client = _client.http = httpx.Client()
    response = client.post(API, headers={"Authorization": f"Bearer {_key()}"}, timeout=timeout,
                           json={"state": state, "model": model, "questions": questions})
    response.raise_for_status()
    return response.json()


Ask = Callable[[str, dict], dict]


def ask_many(jobs: list[tuple[str, dict]], call: Ask, parallel: int) -> list[dict | Exception]:
    """`call` for each (state, questions), several at once. A failed call gives its exception, so
    one column's failure doesn't lose the others."""
    def one(job):
        try:
            return call(*job)
        except Exception as exc:  # noqa: BLE001 - kept per column and reported by the ladder
            return exc

    if not jobs:
        return []
    with ThreadPoolExecutor(max_workers=max(1, min(parallel, len(jobs)))) as pool:
        return list(pool.map(one, jobs))
