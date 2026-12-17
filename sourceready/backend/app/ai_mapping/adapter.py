"""Run the AI mapper on a CSV and return the same result shape as the rules in app/mapping."""

import logging
import os
import re
from functools import cache
from importlib.util import find_spec

from ..mapping.engine import DECISIONS, filled, load_targets, map_table
from ..mapping.profiler import ANALYSIS_ROWS, Table, pick_rows, value_kind
from .catalog import OUR_ID, target_columns
from .mapper import map_source
from .schemas import ColumnMapping, MapRequest, MapResponse

log = logging.getLogger(__name__)
HIDDEN = {"email": "person@example.com", "phone": "555-0100"}
HOW = {
    "direct": "Copy as it is.",
    "nested_path": "Read the value inside this column.",
    "split_string": "Split the text into a list.",
    "wrap_in_array": "Store it as a list with one value.",
    "combine_fields": "Join it with the other columns that go to the same place.",
    "parse_date": "Read as a date.",
    "other": "Needs a custom step.",
}


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def _words(name: str) -> str:
    text = re.sub(r"[_.]+", " ", re.sub(r"([a-z])([A-Z])", r"\1 \2", name)).lower().replace("i18n", "")
    return re.sub(r"\s+", " ", text).strip().capitalize()


@cache
def all_targets() -> list[dict]:
    """Our rule columns, then every other DPD column the AI may pick."""
    targets = [{"id": t["id"], "label": t["label"], "core": t.get("core", False)} for t in load_targets("profile")["targets"]]
    seen = {t["id"] for t in targets}
    for column, spec in target_columns().items():
        for name in [column, *(f"{column}.{f}" for f in spec.get("fields") or {})]:
            target_id = OUR_ID.get(name, name)
            if target_id not in seen:
                seen.add(target_id)
                targets.append({"id": target_id, "label": _words(name), "core": False})
    return targets


def sample_rows(rows: list[tuple], size: int = ANALYSIS_ROWS) -> list[int]:
    """Which rows the AI sees: the same rule as profiler.pick_rows. A table from read_sample
    already holds only those rows, so the AI sees all of them, the same rows the rules saw."""
    return pick_rows([sum(bool(v) for v in row) for row in rows], size)


def clean(column, value: str):
    """A value as the AI may see it: contact details and house numbers hidden. The AI doesn't
    need real ones. Used for Claude's sample rows and JEV's example values alike."""
    if not value:
        return None
    # A phone column's number is hidden, but not a flag in it ("Phone-same or not": Y/N),
    # or the AI would read the flag as a phone number.
    if re.search(r"phone|mobile|(^|_)tel(_|$)|fax", column.key) and len(re.findall(r"\d", value)) >= 7:
        return HIDDEN["phone"]
    if re.search(r"address|street", column.key):
        return re.sub(r"\d", "1", value[:200])
    return HIDDEN.get(value_kind(value), value[:200])


def build_request(table: Table, source_name: str) -> MapRequest:
    """Sample rows (see sample_rows), with values passed through clean()."""
    rows = list(zip(*(c.values for c in table.columns)))
    fullest = sample_rows(rows)

    return MapRequest(
        source_name=source_name,
        sample_rows=[{c.name: clean(c, v) for c, v in zip(table.columns, rows[i])} for i in sorted(fullest)],
    )


def _goes_to(m: ColumnMapping, names: set[str]) -> list[tuple[str, str]]:
    """(source column, target) pairs. In a flat file a struct's fields each come from a column."""
    pairs = []
    for sub in m.sub_fields:
        source = sub.source_field if sub.source_field in names else m.source_fields[0]
        pairs.append((source, f"{m.dpd_column}.{sub.dpd_field}"))
    covered = {source for source, _ in pairs}
    pairs += [(f, m.dpd_column) for f in m.source_fields if f not in covered]
    return [(s if s in names else s.split(".")[0], OUR_ID.get(t, t)) for s, t in pairs]


def to_result(table: Table, answer: MapResponse) -> dict:
    """The AI decides where columns go; the file checks (all rows, not a sample) stay ours."""
    rules = map_table(table)
    names = {c.name for c in table.columns}
    known = {t["id"] for t in all_targets()}
    picks: dict[str, list[tuple[str, ColumnMapping]]] = {}
    # AI suggestions our checks threw away, so the page can say why a column has none.
    dropped = list(answer.dropped)
    for m in answer.mappings:
        for source, target in _goes_to(m, names):
            if source not in names:
                dropped.append(f"{target}: the AI named '{source}', which is not a column in the file")
            elif target not in known:
                dropped.append(f"{source}: the AI chose '{target}', which is not in our column list")
            elif target not in [t for t, _ in picks.get(source, [])]:
                picks.setdefault(source, []).append((target, m))
    reasons = {u.source_field: u.reason for u in answer.unmapped_source_fields}

    # One target per column: when the AI gave a column several, keep the one it is surest of
    # (the first it gave, on a tie).
    for source, options in picks.items():
        picks[source] = [max(options, key=lambda option: option[1].confidence)]
    additions = {n.source_field: n for n in answer.new_columns if n.source_field in names}

    for row in rules["columns"]:
        by_rules, rule_warnings, rule_reason = set(row["targets"]), row["warnings"], row["reason"]
        picked = picks.get(row["source_column"], [])
        ai_reason = reasons.get(row["source_column"], "")
        if ai_reason == "not used by any mapping":
            ai_reason = ""
        row.update(targets=[t for t, _ in picked], how="", warnings=[], new_column=None)
        addition = additions.get(row["source_column"])
        if not row["fill_pct"]:
            # Nothing in it to map, whatever the AI said: left to decide, shown as empty.
            row.update(targets=[], decision="left_to_decide", confidence="none",
                       reason=f"Empty in the {plural(table.rows, 'row')} checked.")
        elif picked:
            # A target makes it mapped; how sure the AI is goes in confidence only ("none": check it).
            (_, m), = picked
            review = m.dpd_column in answer.needs_review
            row["confidence"] = "none" if review else "high" if m.confidence >= 0.85 else "medium"
            row["decision"] = "mapped"
            row["reason"] = m.reason
            row["how"] = (m.notes or HOW.get(m.transform, "")).strip()
            # Our checks of the values still hold when the AI picked the same place.
            if by_rules and by_rules <= set(row["targets"]):
                row["warnings"] = rule_warnings
        elif addition:
            # No existing DPD column holds it: propose the column to add.
            row.update(decision="column_addition", confidence="high" if addition.confidence >= 0.85 else
                       "medium" if addition.confidence >= 0.5 else "none",
                       reason=addition.reason or "No existing DPD column holds this.",
                       new_column={"name": addition.name, "parent": addition.parent,
                                   "type": addition.type, "description": addition.description})
        elif by_rules and not ai_reason:
            # The AI gave it no column, but it has values: our rules' best guess, for a person to check.
            row.update(targets=sorted(by_rules)[:1], decision="mapped", confidence="none", warnings=rule_warnings,
                       reason=" ".join(r for r in (ai_reason or "The AI gave it no column.", rule_reason) if r))
        else:
            row.update(decision="left_to_decide", confidence="none",
                       reason=ai_reason or "The AI did not say where this column goes, and its name matches none of ours.")

    used = {t for row in rules["columns"] for t in row["targets"]}
    rules["missing_core"] = [t["label"] for t in all_targets() if t["core"] and t["id"] not in filled(used)]
    rules["needs_ai"] = []
    rules["summary"] = {d: sum(r["decision"] == d for r in rules["columns"]) for d in DECISIONS}
    return rules | {"method": "ai", "method_note": f"Mapped by AI ({answer.model}) from {plural(min(ANALYSIS_ROWS, table.rows), 'row')}.",
                    "draft_code": answer.mapper_dict, "source_summary": answer.source_summary,
                    "looks_like_profiles": answer.looks_like_profiles, "dropped": dropped}


NAME_PART = re.compile(r"^(first|given|fore|middle|last|family|sur)_?names?$|^(mid|middle)_?init(ial)?$")


def keep_names_whole(table: Table, result: dict) -> None:
    """First, middle and last name go to our full name together. Judged one at a time, some get left out, and half a name is no name."""
    keys = {c.name: c.key for c in table.columns}
    parts = [r for r in result["columns"] if NAME_PART.match(keys.get(r["source_column"], "")) and r["fill_pct"]]
    if not any(re.search("last|family|sur", keys[r["source_column"]]) for r in parts):
        return
    whole = any("fullName" in r["targets"] for r in result["columns"] if r not in parts)
    for row in parts:
        if whole and not row["targets"]:
            row.update(decision="left_to_decide", confidence="none", new_column=None, reason="The full name is already in another column.",
                       check={"by": "rules", "step": "Part of a name", "score": None})
        elif not whole and "fullName" not in row["targets"]:
            row.update(targets=["fullName"], decision="mapped", confidence="medium", new_column=None, warnings=[],
                       how="Join the first, middle and last name.", reason="It is a part of the person's name.",
                       check={"by": "rules", "step": "Part of a name", "score": None})


JOB_WORD = re.compile(r"(^|_)(job_?title|title|position|occupation|designation)(_|$)")
NOT_A_JOB = re.compile(r"date|code|number|(^|_)(id|no|status|year)(_|$)")


def keep_the_job(table: Table, result: dict) -> None:
    """When no column went to the job title but one is named like a job and holds words, use it, for a person to check."""
    if "title" in filled(t for r in result["columns"] for t in r["targets"]):
        return
    columns = {c.name: c for c in table.columns}
    for row in result["columns"]:
        column = columns.get(row["source_column"])
        if column and not row["targets"] and JOB_WORD.search(column.key) and not NOT_A_JOB.search(column.key) and any(re.search(r"[^\W\d_]{4}", v) for v in column.values):
            row.update(targets=["currentPositions.title"], decision="mapped", confidence="none", new_column=None, warnings=[], how="",
                       reason="Its name says it is a job, and no other column gives one.", check={"by": "rules", "step": "Named like a job", "score": None})
            return


def _recount(result: dict) -> None:
    used = {t for row in result["columns"] for t in row["targets"]}
    result["missing_core"] = [t["label"] for t in all_targets() if t["core"] and t["id"] not in filled(used)]
    result["summary"] = {d: sum(r["decision"] == d for r in result["columns"]) for d in DECISIONS}


def _why_not(exc: Exception) -> str:
    if type(exc).__name__ == "AccessDeniedException":
        return "this AWS sign-in is not allowed to read the AI key"
    if type(exc).__name__ in ("ClientError", "NoCredentialsError", "TokenRetrievalError", "SSOTokenLoadError", "LoginRefreshRequired"):
        return "AWS access is missing or has expired"
    if type(exc).__name__ in ("APIConnectionError", "APITimeoutError"):
        return "the AI service could not be reached"
    return f"the AI call failed ({type(exc).__name__})"


def map_with_ai_or_rules(table: Table, source_name: str, llm=None, use_jev: bool | None = None,
                         jev_call=None, name_columns=None) -> dict:
    """Claude proposes (or the rules, when Claude is not set up or fails), then JEV decides each
    column down the ladder in ladder.py. MAPPING_USE_JEV=0 skips JEV. The result says what ran."""
    if use_jev is None:
        use_jev = os.environ.get("MAPPING_USE_JEV", "1") != "0"
    reason, result, candidates = "it is not set up on this computer", None, {}
    if llm or find_spec("anthropic"):
        try:
            if llm is None:
                from .llm_mapper import call_claude as llm
            answer = map_source(build_request(table, source_name), llm)
            result, candidates = to_result(table, answer), answer.candidates
        except Exception as exc:
            log.warning("AI mapping failed: %s", type(exc).__name__)
            reason = _why_not(exc)
    if result is None:
        result = map_table(table) | {"method": "rules", "method_note": f"Mapped by our rules, not by AI, because {reason}.",
                                     "draft_code": ""}
    if use_jev:
        from . import ladder
        try:
            ladder.run(table, result, source_name, candidates, jev_call, name_columns)
        except Exception as exc:
            log.warning("JEV step failed: %s", type(exc).__name__)
            result["method_note"] += f" JEV's check did not run ({type(exc).__name__})."
    keep_names_whole(table, result)
    keep_the_job(table, result)
    _recount(result)
    return result
