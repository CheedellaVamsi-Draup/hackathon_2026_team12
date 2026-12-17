"""The coordinator (Chetan's pipeline.Run): scouts -> analyst -> team lead -> harvester for one brief.

go() returns a run in the same shape as Chetan's pipeline.json, so a live run and his saved 17 Dec runs
read the same; to_result() turns one brief of it into what the Source tab shows.
"""

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from . import config, prompts
from .sanitize import clean

log = logging.getLogger(__name__)

PARTS = ("value", "uniqueness", "trust", "harvestability", "mapping", "freshness")


def _brief_text(brief: dict) -> str:
    return json.dumps({k: v for k, v in brief.items() if k != "local"}, ensure_ascii=False, indent=1)


class Run:
    def __init__(self, brief: dict, client, angles: list[str] | None = None, status: Callable[..., None] | None = None,
                 progress: Callable[[dict], None] | None = None):
        """status(stage=, cost=, ...) at each stage; progress(cost) whenever the counters move inside one."""
        self.brief, self.client = brief, client
        self.angles = angles or []
        self.status = status or (lambda **kw: None)
        if progress:
            client.usage.on_change = progress
        self.key = brief.get("brief_id") or "brief"
        self.problems: list[str] = []  # agents that gave no usable answer; the run goes on without them

    def _stage(self, stage: str, **kw):
        self.status(stage=stage, cost=self.client.usage.summary(), **kw)

    def scouts(self) -> dict:
        def one(angle):
            prefix = angle if angle != "main" else self.key
            user = f'Today is {time.strftime("%Y-%m-%d")}. Brief:\n{_brief_text(self.brief)}\n\n{{"angle_key": "{angle}"}}'
            try:
                data = self.client.run("scout", prompts.scout(angle, prefix), user, config.MODEL_SCOUT)
            except Exception as exc:  # noqa: BLE001 - one scout can't sink the run
                log.warning("Scout %s gave no usable answer: %s", angle, exc)
                return angle, {"failed": f"{type(exc).__name__}: {str(exc)[:200]}"}
            for c in data.get("candidates", []):
                c["angle"] = angle
                if angle != "main" and not str(c.get("id", "")).startswith(angle):
                    c["id"] = f"{angle}-{c.get('id')}"
            return angle, data
        with ThreadPoolExecutor(max_workers=config.MAX_PARALLEL) as ex:
            found = dict(ex.map(one, self.angles or ["main"]))
        failed = [a for a, d in found.items() if "failed" in d]
        if failed and len(failed) == len(found):
            raise RuntimeError(f"Every scout failed; the first said: {found[failed[0]]['failed']}")
        if failed:
            self.problems.append(f"{len(failed)} of {len(found)} scouts gave no usable answer ({', '.join(failed)}); "
                                 "the run went on with the others.")
        return {a: d for a, d in found.items() if a not in failed}

    def analyst(self, cands: list[dict]) -> list[dict]:
        chunks = [cands[i:i + config.ANALYST_CHUNK] for i in range(0, len(cands), config.ANALYST_CHUNK)]

        def one(chunk):
            user = f"Brief:\n{_brief_text(self.brief)}\n\nCandidates to profile (open their URLs):\n" + json.dumps(chunk, ensure_ascii=False, indent=1)
            try:
                return self.client.run("analyst", prompts.analyst(), user, config.MODEL_ANALYST).get("profiles", [])
            except Exception as exc:  # noqa: BLE001 - those candidates stay unprofiled; the others go on
                log.warning("An analyst batch gave no usable answer: %s", exc)
                self.problems.append(f"The analyst gave no usable answer for {len(chunk)} candidates; they were not profiled.")
                return []
        with ThreadPoolExecutor(max_workers=config.MAX_PARALLEL) as ex:
            return [p for ps in ex.map(one, chunks) for p in ps]

    def lead(self, cands: list[dict], profiles: list[dict]) -> dict:
        user = (f"Brief:\n{_brief_text(self.brief)}\n\nScout candidates:\n{json.dumps(cands, ensure_ascii=False, indent=1)}"
                f"\n\nAnalyst profiles:\n{json.dumps(profiles, ensure_ascii=False, indent=1)}")
        data = self.client.run("lead", prompts.lead(), user, config.MODEL_LEAD)
        for d in data.get("decisions", []):  # the total must be the sum of the parts
            score = d.get("score") or {}
            if score:
                score["total"] = sum(_number(score.get(k)) for k in PARTS)
        return data

    def harvester(self, cands: list[dict], profiles: list[dict], lead: dict) -> dict:
        prof = {p.get("id"): p for p in profiles}
        todo = []
        for d in lead.get("decisions", []):
            p = prof.get(d.get("id"), {})
            public = p.get("route") in ("public bulk", "public browsable") or p.get("access") in ("bulk file", "API", "browsable list")
            if d.get("decision") == "shortlist" or (d.get("decision") == "hold" and public):
                todo.append({"decision": d, "profile": p, "scout": next((c for c in cands if c.get("id") == d.get("id")), {})})
        if not todo:
            return {"reports": []}
        user = f"Brief:\n{_brief_text(self.brief)}\n\nSources to check (open their URLs):\n{json.dumps(todo, ensure_ascii=False, indent=1)}"
        return self.client.run("harvester", prompts.harvester(), user, config.MODEL_HARVESTER)

    def go(self) -> dict:
        self._stage("scouts")
        scouts = self.scouts()
        cands, seen = [], set()
        for s in scouts.values():
            for c in s.get("candidates", []):
                if c.get("id") not in seen:
                    seen.add(c.get("id"))
                    cands.append(c)
        self._stage("analyst", candidates=len(cands))
        profiles = self.analyst(cands) if cands else []
        self._stage("team lead", candidates=len(cands))
        lead = self.lead(cands, profiles) if cands else {"decisions": [], "partnership_targets": [], "recommendation":
                                                          "The scouts found no candidate worth a closer look."}
        self._stage("harvester", candidates=len(cands))
        try:
            harvest = self.harvester(cands, profiles, lead)
        except Exception as exc:  # noqa: BLE001 - the shortlist still stands without the collection check
            log.warning("The harvester gave no usable answer: %s", exc)
            self.problems.append("The harvester gave no usable answer, so the shortlist has no collection check.")
            harvest = {"reports": []}
        return self.merge(scouts, cands, profiles, lead, harvest)

    def merge(self, scouts: dict, cands: list[dict], profiles: list[dict], lead: dict, harvest: dict) -> dict:
        prof = {p.get("id"): p for p in profiles}
        dec = {d.get("id"): d for d in lead.get("decisions", [])}
        rep = {r.get("id"): r for r in harvest.get("reports", [])}
        rows = []
        for c in cands:
            cid = c.get("id")
            p, d, r = prof.get(cid), dec.get(cid), rep.get(cid)
            stage = "harvest checked" if r else (d.get("decision") if d else ("profiled" if p else "discovered"))
            rows.append({"id": cid, "scout": c, "analyst": p, "lead": d, "harvest": r, "stage": stage})
        searches = [q for s in scouts.values() for q in s.get("searches", [])]
        rejected = [x for s in scouts.values() for x in s.get("rejected_on_sight", [])]
        decided = lambda kind: sum(1 for x in rows if x["lead"] and x["lead"].get("decision") == kind)
        counts = {"searches": len(searches), "candidates": len(rows), "rejected_on_sight": len(rejected),
                  "profiled": sum(1 for x in rows if x["analyst"]), "shortlisted": decided("shortlist"), "hold": decided("hold"),
                  "rejected": decided("reject"),
                  "harvestable": sum(1 for x in rows if x["harvest"] and str(x["harvest"].get("verdict", "")).startswith("harvestable"))}
        brief = dict(self.brief) | {"deep": bool(self.angles)}
        return clean({
            "run": {"title": f"{brief.get('country')} · {(brief.get('family') or {}).get('name')}", "finished": time.strftime("%Y-%m-%d %H:%M")},
            "briefs": [{"key": self.key, "brief": brief, "candidates": rows, "counts": counts,
                        "scout_meta": {"model": config.MODEL_SCOUT, "searches": searches, "rejected_on_sight": rejected}}],
            "recommendation": lead.get("recommendation"), "partnership_targets": lead.get("partnership_targets"),
            "lead_notes": lead.get("notes"), "cost": self.client.usage.summary(), "problems": self.problems,
        })


def _number(value) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _text(value) -> str | None:
    return None if value in (None, "") else str(value)


ORDER = {"shortlist": 0, "hold": 1, "needs_info": 2, "reject": 3, "profiled": 4, "found": 5}


def to_result(entry: dict, run: dict, saved: bool) -> dict:
    """One brief of a run, as the Source tab shows it: every source with what each agent found, best first."""
    brief = entry.get("brief") or {}
    sources = []
    for row in entry.get("candidates", []):
        s, a, lead, h = row.get("scout") or {}, row.get("analyst") or {}, row.get("lead") or {}, row.get("harvest")
        records, legal, score = a.get("records") or {}, a.get("legal") or {}, lead.get("score") or {}
        download = (h or {}).get("download") or {}
        sources.append({
            "id": str(row.get("id")), "name": s.get("name") or a.get("name") or lead.get("name") or str(row.get("id")),
            "url": s.get("url") or a.get("url"), "publisher": _text(s.get("publisher")), "source_type": _text(s.get("source_type")),
            "region": _text(s.get("region")), "roles": [str(r) for r in s.get("roles_covered") or []],
            "access": _text(a.get("access") or s.get("access_hint")), "why": _text(s.get("why_relevant")),
            "evidence": [{"url": str(e.get("url") or ""), "quote": str(e.get("quote") or "")} for e in s.get("evidence") or [] if isinstance(e, dict)],
            "people_in_scope": _text(records.get("individuals_in_scope")), "records_basis": _text(records.get("basis")),
            "legal": _text(legal.get("verdict")), "legal_basis": _text(legal.get("basis")),
            "new_people": _text(a.get("estimated_new_people")), "issues": [str(i) for i in a.get("issues") or []],
            "decision": lead.get("decision") or ("profiled" if a else "found"),
            "score": _number(score.get("total")) if score else None, "rationale": _text(lead.get("rationale")),
            "gate_failed": _text(lead.get("gate_failed")),
            "harvest": None if not h else {
                "verdict": _text(h.get("verdict")), "download_url": _text(download.get("url")), "format": _text(download.get("format")),
                "pattern": _text(h.get("pattern")), "effort": _text(h.get("effort")), "conditions": [str(c) for c in h.get("conditions") or []]},
        })
    sources.sort(key=lambda x: (ORDER.get(x["decision"], 9), -(x["score"] or 0)))
    meta = entry.get("scout_meta") or {}
    return {
        "key": str(entry.get("key")), "country": brief.get("country") or "", "family": (brief.get("family") or {}).get("name") or "",
        "deep": bool(brief.get("deep")), "counts": {k: _number(v) for k, v in (entry.get("counts") or {}).items()},
        "sources": sources, "recommendation": _text(run.get("recommendation")),
        "partners": [{"name": str(t.get("name") or ""), "holder": _text(t.get("holder")), "people": _text(t.get("people")),
                      "why": _text(t.get("why"))} for t in run.get("partnership_targets") or [] if isinstance(t, dict)],
        "searches": [str(q) for q in meta.get("searches") or []],
        "rejected_on_sight": [{"name": str(x.get("name") or ""), "reason": str(x.get("reason") or "")}
                              for x in meta.get("rejected_on_sight") or [] if isinstance(x, dict)],
        "cost_usd": (run.get("cost") or {}).get("usd"), "finished": (run.get("run") or {}).get("finished"), "saved": saved,
        "problems": [str(x) for x in run.get("problems") or []],
    }
