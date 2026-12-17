"""Agent-team runs in the background: start one, ask how it is going, read its result.

A run takes a few minutes, so it runs in its own thread and the page asks for its stage. Every finished
run is stored in app/agent_store/ (in git, so the whole team gets it) and offered again as a saved run
for its country and family, with no AI call; the Source tab opens the latest one by itself. Chetan's
17 Dec runs (mock_data/agent_runs/) are offered the same way. Runs from before the store are still
read from backend/data/agent_runs/ (local, not in git).
"""

import json
import logging
import threading
import time
import uuid
from functools import lru_cache
from pathlib import Path

from .. import gaps
from .llm import ClaudeClient
from .pipeline import Run, to_result

log = logging.getLogger(__name__)
SAVED = Path(__file__).parents[2] / "mock_data" / "agent_runs"
STORE = Path(__file__).parents[2] / "agent_store"  # finished runs, kept for reuse (in git)
KEPT = Path(__file__).parents[3] / "data" / "agent_runs"  # finished runs from before the store (local only)
_runs: dict[str, dict] = {}
_lock = threading.Lock()


def _set(run_id: str, **change):
    with _lock:
        _runs[run_id].update(change)


def start(country: str, family: str, client_factory=ClaudeClient, wait: bool = False) -> dict:
    """Starts a run for one family. Every run is a deep dive: four scouts, each on its own angle
    (government registers, industry bodies, local named lists, platforms; prompts/angles/). Returns its state at once."""
    brief = gaps.brief(country, family)
    run_id = uuid.uuid4().hex[:12]
    state = {"id": run_id, "country": brief["country"], "family": brief["family"]["name"], "deep": True, "stage": "starting",
             "started": time.strftime("%Y-%m-%d %H:%M:%S"), "finished": None, "error": None, "candidates": None,
             "cost": {"usd": 0, "calls": 0, "searches": 0, "fetches": 0}, "result": None}
    with _lock:
        _runs[run_id] = state

    def work():
        try:
            from .prompts import ANGLES
            run = Run(brief, client_factory(), angles=list(ANGLES),
                      status=lambda stage, cost, **kw: _set(run_id, stage=stage, cost=cost, candidates=kw.get("candidates")),
                      progress=lambda cost: _set(run_id, cost=cost))
            pipeline = run.go()
            result = to_result(pipeline["briefs"][0], pipeline, saved=False)
            _set(run_id, stage="done", finished=time.strftime("%Y-%m-%d %H:%M:%S"), result=result, cost=pipeline["cost"])
            STORE.mkdir(parents=True, exist_ok=True)
            (STORE / f"{run_id}.json").write_text(json.dumps(get(run_id), ensure_ascii=False, indent=1))
            _saved.cache_clear()  # offered as a saved run at once
        except Exception as exc:  # the page says what went wrong; the details go to the log
            log.exception("Agent run %s failed", run_id)
            _set(run_id, stage="failed", finished=time.strftime("%Y-%m-%d %H:%M:%S"), error=f"{type(exc).__name__}: {str(exc)[:300]}")

    thread = threading.Thread(target=work, name=f"agents-{run_id}", daemon=True)
    thread.start()
    if wait:
        thread.join()
    return get(run_id)


def get(run_id: str) -> dict | None:
    with _lock:
        if run_id in _runs:
            return json.loads(json.dumps(_runs[run_id]))
    for folder in (STORE, KEPT):
        path = folder / f"{run_id}.json"
        if run_id.isalnum() and path.exists():
            return json.loads(path.read_text())
    return None


@lru_cache(maxsize=1)
def _saved() -> dict[str, dict]:
    """The saved runs, by key: Chetan's 17 Dec runs (his pipeline.json, one example per brief), our live runs
    copied in by hand (mock_data/agent_runs/live-<id>.json) and every finished run in the store."""
    out = {}
    for path in [*sorted(SAVED.glob("*.json")), *sorted(STORE.glob("*.json"))]:
        run = json.loads(path.read_text())
        if run.get("result"):  # one of ours: a finished run's state with its result
            result = run["result"] | {"key": f"run-{run['id']}", "saved": True, "deep": bool(run.get("deep"))}
            out[result["key"]] = result
            continue
        for entry in run.get("briefs", []):
            result = to_result(entry, run if len(run["briefs"]) == 1 else {}, saved=True)
            result["finished"] = result["finished"] or "2026-12-17"
            out[result["key"]] = result
    return out


def examples() -> list[dict]:
    """Newest first, so a family's latest saved run is offered first."""
    runs = sorted(_saved().values(), key=lambda r: r["finished"] or "", reverse=True)
    return [{"key": r["key"], "country": r["country"], "family": r["family"], "deep": r["deep"], "counts": r["counts"],
             "finished": r["finished"], "cost_usd": r.get("cost_usd")} for r in runs]


def example(key: str) -> dict | None:
    return _saved().get(key)
