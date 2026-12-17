"""Claude proposes, JEV decides, code applies the ladder.

After Claude's answer (or the rules', when Claude is down) every column with values goes down
these steps until one decides. The numbers are in ladder.yaml.

  1. Empty column, or a yes/no flag about another column (rules) -> left to decide
  2. JEV target confidence at or above sure_at         -> mapped, High (a place JEV is sure of
                                                          wins, even for file data like created_at)
  3. JEV about_person below not_person_below           -> left to decide
  4. Else, JEV's best real place: second check, JEV holds_field
                                                       -> at or above second_check_at: mapped, Medium
  5. Second check low                                  -> Claude's new column if JEV agrees it is new,
                                                          else Claude's pick (else JEV's), mapped, Not sure
  6. No real place: JEV is_new at or above new_at, and about_person at or above new_needs_person_at
                                                       -> column addition, named by Claude
  7. Otherwise                                         -> closest place Not sure, or left to decide

Then two columns on the same single-value DPD place: the higher score keeps it, the other takes
its next choice (Not sure) or is left to decide. If JEV can't be reached, Claude's picks stay
and are marked Not sure. Each row's `check` says which step decided it, and with what score.
"""

import logging
import re
from functools import cache

from ..mapping.engine import DECISIONS, filled, load_targets, map_table
from ..mapping.profiler import Table
from . import jev
from .adapter import all_targets, clean, plural
from .catalog import OUR_ID, choosable_columns, struct_fields

log = logging.getLogger(__name__)
NONE = "none"
NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
WORD = re.compile(r"[a-z]+|\d+")
SKIP = {"of", "or", "and", "the", "not", "a", "to", "in", "is", "no", "y", "n", "flag", "date", "code", "id"}


def _words(text: str) -> set[str]:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower()
    return {w for w in WORD.findall(text) if w not in SKIP}


@cache
def targets() -> dict[str, dict]:
    """Every place a column can go, by our id: label, description, words to match, and whether
    several columns may fill it (first and last name both go to the name)."""
    out = {t["id"]: {"label": t["label"], "description": t["label"], "words": set(), "multi": False}
           for t in all_targets()}
    for rule in load_targets("profile")["targets"]:
        out[rule["id"]].update(multi=bool(rule.get("parts")), words=_words(rule["id"] + " " + rule["label"]))
    for column, spec in choosable_columns().items():
        fields = struct_fields(column)
        for name, field in [(column, spec), *((f"{column}.{f}", d) for f, d in fields.items())]:
            target = out.get(OUR_ID.get(name, name))
            if target is None or (name == column and fields):
                continue  # a group itself is never a place: its fields are
            field = field or {}
            target["description"] = field.get("description") or target["description"]
            target["words"] |= _words(name) | {w for s in field.get("seen_as", []) for w in _words(s)}
            if str(field.get("type", "")).startswith("array<string") and not fields:
                target["multi"] = True
    return out


def shortlist(name: str, *ranked: list[str], size: int) -> list[str]:
    """The places offered to JEV: Claude's and the rules' first, then the closest by name."""
    known = targets()
    seen: list[str] = []
    for group in ranked:
        for target in group:
            target = OUR_ID.get(target, target)
            if target in known and target not in seen:
                seen.append(target)
    words = _words(name)
    by_name = sorted(known, key=lambda t: -len(words & known[t]["words"]))
    seen += [t for t in by_name if words & known[t]["words"] and t not in seen]
    return seen[:size]


def derived_flag(column, cfg: dict) -> bool:
    """A column of a few values whose header says it compares or describes another column (step 1b)."""
    values = {v.strip().lower() for v in column.values if v and v.strip()}
    return 0 < len(values) <= cfg["derived_flag_max_values"] and bool(re.search(cfg["derived_flag_header"], column.name))


def state(table: Table, column, row: dict, source_name: str, size: int) -> str:
    """What JEV reads about one column: the file's name, the column, and example values (hidden as
    for Claude). Nothing from Claude's answer, so the same column always reads the same."""
    examples = []
    for value in column.values:
        value = clean(column, value)
        if value and value not in examples:
            examples.append(value)
        if len(examples) == size:
            break
    return (f"File: {source_name}.\n"
            f'Column: "{column.name}"\n'
            f"Filled in {row['fill_pct']:.0f}% of the {plural(table.rows, 'row')} checked, "
            f"{plural(row['distinct'], 'different value')}.\n"
            "Example values: " + " | ".join(f'"{v}"' for v in examples))


def first_questions(cfg: dict, options: list[str]) -> dict:
    q = cfg["questions"]
    known = targets()
    listed = "; ".join(f"{known[t]['label']} ({known[t]['description']})" for t in options) or "none"
    questions = {"about_person": dict(q["about_person"]),
                 "is_new": dict(q["is_new"], instructions=q["is_new"]["instructions"].format(fields=listed))}
    if options:
        criteria = {t: f"{known[t]['label']}: {known[t]['description']}" for t in options}
        questions["target"] = dict(q["target"], criteria=criteria | {NONE: "None of these fields holds this information"})
    return questions


def second_question(cfg: dict, target: str) -> dict:
    known = targets()[target]
    q = dict(cfg["questions"]["holds_field"])
    q["instructions"] = q["instructions"].format(field=known["label"], description=known["description"])
    return {"holds_field": q}


def _new_name(source: str) -> dict:
    """A column name made from the header, when Claude can't name it: CONTINUING EDUCATION FLAG ->
    continuingEducationFlag."""
    words = re.findall(r"[A-Za-z0-9]+", source) or ["column"]
    name = words[0].lower() + "".join(w.capitalize() for w in words[1:])
    if not name[0].isalpha():
        name = "column" + name
    return {"name": name, "parent": "", "type": "text", "description": f"From the source column {source}."}


def _usable(new: dict | None) -> dict | None:
    """A proposed new column if it can be added: a valid name, a real group, not an existing column."""
    if not new or not NAME.match(str(new.get("name", ""))):
        return None
    new = {k: new.get(k, "") for k in ("name", "parent", "type", "description")}
    if new["parent"] and not struct_fields(new["parent"]):
        new["parent"] = ""
    taken = struct_fields(new["parent"]) if new["parent"] else choosable_columns()
    if new["name"] in taken or new["type"] not in ("text", "number", "date", "boolean", "list"):
        return None
    return new


def run(table: Table, result: dict, source_name: str, candidates: dict | None = None,
        call=None, name_columns=None, cfg: dict | None = None) -> dict:
    """The ladder over `result` (to_result's or map_table's), changed in place and returned.
    `call(state, questions)` asks JEV; `name_columns(columns, summary)` asks Claude for names."""
    cfg = cfg or jev.config()
    call = call or (lambda s, q: jev.ask(s, q, cfg["model"], cfg["timeout_seconds"]))
    candidates = candidates or {}
    by_claude = result["method"] == "ai"
    rules = {r["source_column"]: r for r in map_table(table)["columns"]}
    columns = {c.name: c for c in table.columns}
    known = targets()
    summary = result.get("source_summary", "")

    todo, jobs = [], []
    for row in result["columns"]:
        name = row["source_column"]
        row["check"] = None
        if not row["fill_pct"]:
            row.update(targets=[], decision="left_to_decide", confidence="none", new_column=None,
                       check={"by": "rules", "step": "Empty", "score": None})
            continue
        if derived_flag(columns[name], cfg):
            row.update(targets=[], decision="left_to_decide", confidence="none", new_column=None, how="",
                       warnings=[], reason="A flag computed from other columns in the file.",
                       check={"by": "rules", "step": "Derived flag", "score": None})
            continue
        claude_pick = row["targets"] if by_claude else []
        # Sorted, so JEV reads the same options in the same order whatever order they were found in.
        options = sorted(shortlist(name, claude_pick, candidates.get(name, []), rules[name]["targets"],
                                   size=cfg["max_candidates"]))
        todo.append((row, options, list(claude_pick), row.get("new_column") if by_claude else None))
        jobs.append((state(table, columns[name], row, source_name, cfg["examples"]),
                     first_questions(cfg, options)))

    answers = jev.ask_many(jobs, call, cfg["max_parallel"])
    failed = sum(isinstance(a, Exception) for a in answers)
    model = next((a.get("model") for a in answers if isinstance(a, dict) and a.get("model")), cfg["model"])

    second, naming = [], []
    for (row, options, pick, proposed), answer, job in zip(todo, answers, jobs):
        if isinstance(answer, Exception):
            log.warning("JEV failed for a column: %s", type(answer).__name__)
            if row["decision"] == "mapped":
                row["confidence"] = "none"
            row["check"] = {"by": "claude" if by_claude else "rules", "step": "JEV unavailable", "score": None}
            continue
        a = answer.get("answers", {})
        about = float(a.get("about_person", {}).get("noul", 1.0))
        target = a.get("target", {})
        chosen, sure = target.get("choice", NONE), float(target.get("confidence", 0.0))
        row["_probabilities"] = target.get("probabilities", {})
        row["_options"] = options
        row["_proposed"] = _usable(proposed)
        is_new = float(a.get("is_new", {}).get("noul", 0.0))

        row["_is_new"] = is_new
        # A new column needs both: JEV sees it as new, and as clearly about the person (not an id
        # or a count of the file).
        row["_new_ok"] = is_new >= cfg["new_at"] and about >= cfg["new_needs_person_at"]
        # JEV's best real place, even when "none" won narrowly.
        best = _best(row, set()) if chosen == NONE else chosen
        best_p = float(row["_probabilities"].get(best, sure)) if best else 0.0
        if chosen != NONE and chosen in known and sure >= cfg["sure_at"]:
            _map(row, chosen, "high", "JEV's pick", sure, pick, rules)           # step 2
        elif about < cfg["not_person_below"]:                                   # step 3
            _left(row, f"Not information about the person (JEV {about:.2f}).", "Not about the person", about)
        elif best in known and (chosen != NONE or best_p >= cfg["consider_at"]):
            # Also when Claude proposed a new column: an existing place JEV confirms wins over it.
            second.append((row, best, best_p, pick, job[0]))                     # step 4
        elif row["_new_ok"]:                                                    # step 6
            row["_score"] = is_new
            new = _usable(proposed)
            if new:
                _add(row, new, is_new, "Claude proposed it")
            else:
                naming.append(row)
        else:                                                                   # step 7
            closest = _best(row, set())
            if closest and best_p >= cfg["consider_at"]:
                _map(row, closest, "none", "Closest place (JEV doesn't see it as new)", is_new, pick, rules)
            elif is_new >= cfg["new_at"]:
                _left(row, f"Not clearly about the person (JEV {about:.2f}), so no new column is proposed.",
                      "Not clearly about the person", about)
            else:
                _left(row, f"No DPD place fits, and JEV doesn't see it as new information ({is_new:.2f}).",
                      "Not new", is_new)

    checks = jev.ask_many([(s, second_question(cfg, t)) for _, t, _, _, s in second], call, cfg["max_parallel"])
    for (row, chosen, sure, pick, _), check in zip(second, checks):
        holds = None if isinstance(check, Exception) else check.get("answers", {}).get("holds_field", {}).get("noul")
        if holds is not None and float(holds) >= cfg["second_check_at"]:
            _map(row, chosen, "medium", "Second check", float(holds), pick, rules)   # step 4
        elif row["_proposed"] and row["_new_ok"]:                                     # step 5, Claude's column
            row["_score"] = row["_is_new"]
            _add(row, row["_proposed"], row["_is_new"], "Claude proposed it")
        elif pick:                                                                    # step 5
            _map(row, pick[0], "none", "Claude's pick, JEV unsure", sure, pick, rules)
        elif row["_new_ok"]:                                                          # step 6
            row["_score"] = row["_is_new"]
            naming.append(row)
        else:                                                                         # step 5, no Claude pick
            _map(row, chosen, "none", "JEV's pick, unsure", sure, pick, rules)

    if naming:
        names = {}
        try:
            names = (name_columns or _claude_names)(
                [{"source_field": r["source_column"], "examples": r["examples"][:5]} for r in naming], summary)
        except Exception as exc:  # noqa: BLE001 - the header-made name is used instead
            log.warning("Naming new columns failed: %s", type(exc).__name__)
        for row in naming:
            new = _usable(names.get(row["source_column"]))
            _add(row, new or _new_name(row["source_column"]), row["_score"],
                 "Named by Claude" if new else "Named from the header, check it")

    _resolve_conflicts(result["columns"], rules, cfg["next_choice_at"])
    for row in result["columns"]:
        for key in ("_probabilities", "_options", "_score", "_proposed", "_is_new", "_new_ok"):
            row.pop(key, None)

    used = {t for row in result["columns"] for t in row["targets"]}
    result["missing_core"] = [t["label"] for t in all_targets() if t["core"] and t["id"] not in filled(used)]
    result["summary"] = {d: sum(r["decision"] == d for r in result["columns"]) for d in DECISIONS}
    first = "Claude proposed" if by_claude else "Our rules proposed (Claude was not available)"
    if failed == len(jobs) and jobs:
        result["method_note"] += " JEV could not be reached, so its checks were skipped and the picks are marked Not sure."
    else:
        result["method_note"] = (f"{first}, JEV ({model}) decided, from {plural(table.rows, 'row')}."
                                 + (f" JEV failed on {plural(failed, 'column')}, kept as Not sure." if failed else ""))
        result["method"] = "ai"
    return result


def _claude_names(columns: list[dict], summary: str) -> dict:
    from .llm_mapper import name_new_columns
    return name_new_columns(columns, summary)


def _best(row: dict, taken: set[str]) -> str | None:
    """JEV's most likely place for the row among those offered, leaving out `taken`."""
    probabilities = row.get("_probabilities") or {}
    options = [t for t in row.get("_options", []) if t not in taken and t in probabilities]
    return max(options, key=lambda t: probabilities[t], default=None)


def _map(row: dict, target: str, confidence: str, step: str, score: float, pick: list[str], rules: dict) -> None:
    label = targets()[target]["label"]
    agrees = target in pick
    by_rules = set(rules[row["source_column"]]["targets"])
    row.update(targets=[target], decision="mapped", confidence=confidence, new_column=None, _score=score,
               check={"by": "jev", "step": step, "score": round(score, 2)},
               warnings=rules[row["source_column"]]["warnings"] if target in by_rules else [])
    if not agrees:
        row["how"] = ""
        was = ", ".join(targets()[t]["label"] for t in pick if t in targets())
        row["reason"] = f"JEV chose {label} ({score:.2f})" + (f" over Claude's {was}." if was else ".")


def _add(row: dict, new: dict, score: float, how_named: str) -> None:
    # Claude's reason stays when Claude proposed the addition; otherwise say JEV found it.
    reason = row["reason"] if row["decision"] == "column_addition" and row.get("reason") else \
        f"No existing DPD column holds this; JEV sees it as new information ({score:.2f})."
    row.update(targets=[], decision="column_addition", confidence="high" if score >= 0.75 else "medium",
               new_column=new, how="", warnings=[], reason=reason,
               check={"by": "jev", "step": f"New column · {how_named}", "score": round(score, 2)})


def _left(row: dict, reason: str, step: str, score: float) -> None:
    row.update(targets=[], decision="left_to_decide", confidence="none", new_column=None, how="", warnings=[],
               reason=reason, check={"by": "jev", "step": step, "score": round(score, 2)})


def _resolve_conflicts(rows: list[dict], rules: dict, floor: float) -> None:
    """Two columns on one single-value place: the higher score keeps it. The other takes its next
    choice (Not sure) when JEV gives it at least `floor`; else Claude's proposed new column, if
    there was one; else it is left to decide."""
    known = targets()
    # Only rows JEV scored: a row it never answered keeps Claude's pick, as marked.
    mapped = sorted((r for r in rows if r["decision"] == "mapped" and r["targets"] and "_score" in r),
                    key=lambda r: -r["_score"])
    taken: dict[str, str] = {}
    for row in mapped:
        target = row["targets"][0]
        if known.get(target, {}).get("multi") or target not in taken:
            taken.setdefault(target, row["source_column"])
            continue
        holder = taken[target]
        single = {t for t, s in taken.items() if not known.get(t, {}).get("multi")}
        nxt = _best(row, single | {target})
        if nxt and float(row["_probabilities"][nxt]) < floor:
            nxt = None
        if not nxt and row.get("_proposed"):
            row["decision"] = "left_to_decide"  # so _add writes JEV's reason, not Claude's mapping reason
            _add(row, row["_proposed"], row["_score"], "Claude proposed it, its closest place is taken")
            row["confidence"] = "none"
            row["reason"] = f"{holder} holds {known[target]['label']} with a higher score, so this is kept as the new column Claude proposed."
        elif nxt:
            row.update(targets=[nxt], confidence="none", how="",
                       warnings=rules[row["source_column"]]["warnings"] if nxt in rules[row["source_column"]]["targets"] else [],
                       reason=f"{holder} holds {known[target]['label']} with a higher score, so this takes its next choice.",
                       check={"by": "jev", "step": "Next choice (place taken)",
                              "score": round(float(row["_probabilities"][nxt]), 2)})
            taken[nxt] = row["source_column"]
        else:
            _left(row, f"{holder} holds {known[target]['label']} with a higher score, and JEV offered no other place.",
                  "Place taken", row.get("_score") or 0)
