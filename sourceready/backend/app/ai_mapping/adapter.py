"""Run the AI mapper on a CSV and return the same result shape as the rules in app/mapping."""

import logging
import re
from functools import cache
from importlib.util import find_spec

from ..mapping.engine import load_targets, map_table
from ..mapping.profiler import Table, value_kind
from .catalog import target_columns
from .mapper import map_source
from .schemas import ColumnMapping, MapRequest, MapResponse

log = logging.getLogger(__name__)
SAMPLE_ROWS = 10
HIDDEN = {"email": "person@example.com", "phone": "555-0100"}
# The same column under the name our rules already use.
OUR_ID = {
    "publicLink": "linkedin_url",
    "mvp_company_name": "currentPositions.companyName",
    "primary_specialties": "specialty",
    "education.schoolName": "education.university",
    "education.degree_name": "education.degree",
    "education.endDateYear": "education.endDate",
    "education.i18nEndDate": "education.endDate",
    "certification.i18nStartDate": "certification.startDate",
    "certification.i18nEndDate": "certification.endDate",
}
HOW = {
    "direct": "Copy as it is.",
    "nested_path": "Read the value inside this column.",
    "split_string": "Split the text into a list.",
    "wrap_in_array": "Store it as a list with one value.",
    "combine_fields": "Join it with the other columns that go to the same place.",
    "parse_date": "Read as a date.",
    "other": "Needs a custom step.",
}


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


def sample_rows(rows: list[tuple], size: int = SAMPLE_ROWS) -> list[int]:
    """Which rows the AI sees, in file order. Half are the fullest rows, so it sees what every
    column can hold; half are spread evenly through the file, so it also sees ordinary rows.
    Fullest rows alone can mislead: in a licence file they are the businesses, which have an
    address and phone filled in, though most rows are people."""
    by_fullness = sorted(range(len(rows)), key=lambda i: -sum(bool(v) for v in rows[i]))
    picked = by_fullness[: (size + 1) // 2]
    spread = size - len(picked)
    if spread and rows:
        step = len(rows) / spread
        for k in range(spread):
            i = int(k * step + step / 2)  # the middle of each slice of the file
            while i in picked and i + 1 < len(rows):
                i += 1
            if i not in picked:
                picked.append(i)
    for i in by_fullness:  # a short file: top up with the next fullest
        if len(picked) >= min(size, len(rows)):
            break
        if i not in picked:
            picked.append(i)
    return sorted(picked)


def build_request(table: Table, source_name: str) -> MapRequest:
    """Sample rows (see sample_rows), with contact details and house numbers hidden. The AI
    doesn't need real ones."""
    rows = list(zip(*(c.values for c in table.columns)))
    fullest = sample_rows(rows)

    def clean(column, value: str):
        if not value:
            return None
        if re.search(r"phone|mobile|(^|_)tel(_|$)|fax", column.key):
            return HIDDEN["phone"]
        if re.search(r"address|street", column.key):
            return re.sub(r"\d", "1", value[:200])
        return HIDDEN.get(value_kind(value), value[:200])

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
    for m in answer.mappings:
        for source, target in _goes_to(m, names):
            if source in names and target in known and target not in [t for t, _ in picks.get(source, [])]:
                picks.setdefault(source, []).append((target, m))
    reasons = {u.source_field: u.reason for u in answer.unmapped_source_fields}

    for row in rules["columns"]:
        by_rules, rule_warnings = set(row["targets"]), row["warnings"]
        picked = picks.get(row["source_column"], [])
        row.update(targets=[t for t, _ in picked], how="", warnings=[])
        if picked:
            sure = min(m.confidence for _, m in picked)
            review = any(m.dpd_column in answer.needs_review for _, m in picked)
            row["confidence"] = "none" if review else "high" if sure >= 0.85 else "medium"
            row["decision"] = "review" if review else "map"
            row["reason"] = " ".join(dict.fromkeys(m.reason for _, m in picked))
            row["how"] = " ".join(dict.fromkeys(m.notes or HOW.get(m.transform, "") for _, m in picked)).strip()
            # Our checks of the values still hold when the AI picked the same place.
            if by_rules and by_rules <= set(row["targets"]):
                row["warnings"] = rule_warnings
        elif row["source_column"] in reasons and reasons[row["source_column"]] != "not used by any mapping":
            row.update(decision="skip", confidence="high", reason=reasons[row["source_column"]])
        else:
            row.update(decision="review", confidence="none", reason="The AI did not say where this column goes.")

    used = {t for row in rules["columns"] for t in row["targets"]}
    rules["missing_core"] = [t["label"] for t in all_targets() if t["core"] and t["id"] not in used]
    rules["needs_ai"] = []
    rules["summary"] = {d: sum(r["decision"] == d for r in rules["columns"]) for d in ("map", "skip", "review")}
    return rules | {"method": "ai", "method_note": f"Mapped by AI ({answer.model}) from {min(SAMPLE_ROWS, table.rows)} rows.",
                    "draft_code": answer.mapper_dict}


def _why_not(exc: Exception) -> str:
    if type(exc).__name__ == "AccessDeniedException":
        return "this AWS sign-in is not allowed to read the AI key"
    if type(exc).__name__ in ("ClientError", "NoCredentialsError", "TokenRetrievalError", "SSOTokenLoadError", "LoginRefreshRequired"):
        return "AWS access is missing or has expired"
    if type(exc).__name__ in ("APIConnectionError", "APITimeoutError"):
        return "the AI service could not be reached"
    return f"the AI call failed ({type(exc).__name__})"


def map_with_ai_or_rules(table: Table, source_name: str, llm=None) -> dict:
    """The AI when it is set up and answers, otherwise the rules. The result says which."""
    reason = "it is not set up on this computer"
    if llm or find_spec("anthropic"):
        try:
            if llm is None:
                from .llm_mapper import call_claude as llm
            return to_result(table, map_source(build_request(table, source_name), llm))
        except Exception as exc:
            log.warning("AI mapping failed: %s", type(exc).__name__)
            reason = _why_not(exc)
    return map_table(table) | {"method": "rules", "method_note": f"Mapped by our rules, not by AI, because {reason}.", "draft_code": ""}
