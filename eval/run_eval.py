"""Score the mapper against the hand-written vendor mappings in draup_etl.

    .venv/bin/python eval/run_eval.py                     # every vendor with an input, 3 runs each
    .venv/bin/python eval/run_eval.py cms --runs 1
    .venv/bin/python eval/run_eval.py --seen-as hide      # only the leave-one-out setting

Inputs: eval/inputs/<vendor>.csv (real rows, from fetch_samples.py). Answer keys:
eval/answer_keys/<vendor>.json, written from the vendor's mapping code.

What is scored
- Pairs (DPD column, source column): precision = right pairs / proposed pairs, recall = right
  pairs / answer-key pairs. A key entry whose source columns are not in the input is skipped
  (the vendor's data no longer carries it) and listed.
- Struct fields (DPD column, DPD field, source field), e.g. currentPositions.companyName <-
  company_name: recall over the key's fields present in the 20 sample rows, precision over
  proposed fields of key columns.
- headline/raw_headline and summary/raw_summary count as the same column: the pipeline fills
  one from the other.

Modes, from the same Claude call per run: `ai` (Claude alone), `ai+rules` (what the API returns:
the rules replace Claude's low-score mappings) and `rules` (the fallback rules alone, no AI).

seen_as: `hide` removes every source name of the vendor under test from the catalog's
`seen_as` examples, because those examples were written from these same mappings (the
leave-one-out, the honest number). `keep` leaves them in. Default: both.
"""

import argparse
import copy
import json
import os
import re
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import app  # noqa: E402,F401  loads .env
from app.csv_input import request_from_csv_text  # noqa: E402
from app.fallback.convert import run_rules  # noqa: E402
from app.llm_mapper import MODEL, call_claude  # noqa: E402
from app.mapper import check_mappings, field_paths, map_source  # noqa: E402
from app.schemas import ColumnMapping, MapRequest, SourceColumn  # noqa: E402

KEYS = ROOT / "eval" / "answer_keys"
INPUTS = ROOT / "eval" / "inputs"
RESULTS = ROOT / "eval" / "results"
EQUIV = {"headline": "raw_headline", "raw_headline": "headline",
         "summary": "raw_summary", "raw_summary": "summary"}


# ------------------------------------------------------------------ answer key
class Key:
    """An answer key resolved against one input.

    pairs:  {(DPD column, source column)} the hand mapping fills from columns this input has
    alts:   {DPD column: [source sets]} other columns that carry the same values
    slots:  {(DPD column, struct field): {accepted sources}} for key columns that list fields
    """

    def __init__(self, vendor, header, sample_paths):
        self.raw = json.loads((KEYS / f"{vendor}.json").read_text())
        self.pairs, self.alts, self.slots, self.skipped, self.names = set(), {}, {}, [], set()
        for col, e in self.raw["columns"].items():
            options = [e["from"]] + e.get("alternatives", [])
            self.names |= {s for opt in options for s in opt}
            for sources in (e.get("fields") or {}).values():
                self.names |= set(sources)
            here = lambda s: s in header or s in sample_paths  # noqa: E731  (dotted paths: profile.full_name)
            primary = [s for s in e["from"] if here(s)]
            if not primary:
                # the vendor renamed the column: score the first alternative it carries
                alt = next((opt for opt in e.get("alternatives", []) if all(here(s) for s in opt)), None)
                if alt is None:
                    self.skipped.append(f"{col} <- {e['from']}: not in this input")
                    continue
                primary, rest = alt, []
            else:
                rest = [opt for opt in e.get("alternatives", []) if all(here(s) for s in opt)]
            self.pairs |= {(col, s) for s in primary}
            if rest:
                self.alts[col] = rest
            for field, sources in (e.get("fields") or {}).items():
                ok = {s for s in sources
                      if any(f"{src}.{s}" in sample_paths for src in primary) or (s in primary and here(s))}
                if ok:
                    self.slots[(col, field)] = ok

    @property
    def columns(self):
        return {c for c, _ in self.pairs}

    @property
    def struct_columns(self):
        return {c for c, _ in self.slots}


# ------------------------------------------------------------------ scoring
def _norm(col, key_cols):
    return EQUIV[col] if col not in key_cols and EQUIV.get(col) in key_cols else col


def predicted(mappings, key_cols):
    pairs, slots = set(), {}
    for m in mappings:
        col = _norm(m.dpd_column, key_cols)
        for s in m.source_fields:
            pairs.add((col, s))
        for sf in m.sub_fields:
            # Claude sometimes lists several sources in one string: "link.facebook / link.twitter"
            for src in re.split(r"\s*(?:/|,|\|)\s+|\s+(?:/|,|\|)\s*", sf.source_field.strip()):
                for parent in m.source_fields:  # "experience.title" and "title" are the same field
                    if src.startswith(parent + "."):
                        src = src[len(parent) + 1:]
                    elif parent.endswith("." + src):  # the column itself, named by its last part
                        src = parent
                slots.setdefault((col, sf.dpd_field), set()).add(src)
    return pairs, slots


def _prf(tp, proposed, expected):
    p = tp / proposed if proposed else 0.0
    r = tp / expected if expected else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def score(mappings, key):
    p_pairs, p_slots = predicted(mappings, key.columns)
    tp = p_pairs & key.pairs
    accepted_extra = set()
    for col, options in key.alts.items():  # an alternative column set stands for the key's columns
        proposed = {s for c, s in p_pairs if c == col}
        if any(set(opt) <= proposed for opt in options):
            tp |= {pr for pr in key.pairs if pr[0] == col}
            accepted_extra |= {(col, s) for opt in options for s in opt}
    wrong = p_pairs - key.pairs - accepted_extra
    precision, recall, f1 = _prf(len(tp), len(tp) + len(wrong), len(key.pairs))

    scored = {k: v for k, v in p_slots.items() if k[0] in key.struct_columns}
    slot_tp = {k for k, v in scored.items() if k in key.slots and v & key.slots[k]}
    sub_p, sub_r, sub_f1 = _prf(len(slot_tp), len(scored), len(key.slots))
    return {
        "precision": precision, "recall": recall, "f1": f1,
        "sub_precision": sub_p, "sub_recall": sub_r, "sub_f1": sub_f1,
        "missed": sorted(f"{c} <- {s}" for c, s in key.pairs - tp),
        "wrong": sorted(f"{c} <- {s}" for c, s in wrong),
        "missed_fields": sorted(f"{c}.{f} <- {'/'.join(sorted(key.slots[(c, f)]))}"
                                for c, f in set(key.slots) - slot_tp),
        "wrong_fields": sorted(f"{c}.{f} <- {'/'.join(sorted(v))}"
                               for (c, f), v in scored.items() if (c, f) not in slot_tp),
    }


# ------------------------------------------------------------------ run
SCHEMAS = ROOT / "eval" / "schemas"


def available(vendor, kind):
    return (INPUTS / f"{vendor}.csv").exists() if kind == "rows" else (SCHEMAS / f"{vendor}.json").exists()


def _load(vendor, kind):
    """rows: the real sample CSV (Claude sees 20 rows, the rules check them all).
    schema: column names, types and nested field names only; no rows, so no rules."""
    if kind == "rows":
        text = (INPUTS / f"{vendor}.csv").read_text(encoding="utf-8-sig")
        request = request_from_csv_text(text, vendor)
        paths = field_paths(request.sample_rows)
    else:
        text = None
        schema = json.loads((SCHEMAS / f"{vendor}.json").read_text())
        request = MapRequest(source_name=vendor, sample_rows=[],
                             columns=[SourceColumn(**c) for c in schema["columns"]])
        paths = request.declared_paths()
    key = Key(vendor, {c.name for c in request.columns}, paths)
    return text, request, key


def _modes(proposal, request, text):
    ai = check_mappings([ColumnMapping(**m) for m in proposal.get("mappings", [])], request)[0]
    if text is None:
        return {"ai": ai}  # no rows: the rules cannot run, so ai+rules is the same as ai
    merged = map_source(request, lambda r: copy.deepcopy(proposal), text).mappings
    return {"ai": ai, "ai+rules": merged}


def _base(vendor, kind, text, request, key):
    out = {"vendor": vendor, "input_kind": kind, "input": key.raw["input"], "rows_in_file": None,
           "sample_rows": len(request.sample_rows), "columns": len(request.columns),
           "key_pairs": len(key.pairs), "key_fields": len(key.slots), "skipped": key.skipped, "modes": {}}
    if text is not None:
        rules = run_rules(request, text)
        maps = check_mappings([m.model_copy(deep=True) for m in rules.mappings], request)[0] if rules else []
        out["rows_in_file"] = rules.data_checks.rows_checked if rules else None
        out["modes"]["rules"] = [score(maps, key)]
    return out


def evaluate(vendor, kind, runs, seen_as_modes, raw_dir):
    text, request, key = _load(vendor, kind)
    out, raw = _base(vendor, kind, text, request, key), []
    for seen_as in seen_as_modes:
        hide = key.names if seen_as == "hide" else None
        for i in range(runs):
            t0 = time.time()
            try:
                proposal = call_claude(request, exclude_seen_as=hide)
            except Exception as e:
                print(f"  {vendor} ({kind}) {seen_as} run {i + 1}: Claude failed: {type(e).__name__}: {e}", flush=True)
                continue
            secs = time.time() - t0
            raw.append({"seen_as": seen_as, "run": i + 1, "seconds": round(secs, 1), "proposal": proposal})
            for mode, maps in _modes(proposal, request, text).items():
                sc = score(maps, key)
                sc["seconds"] = round(secs, 1)
                out["modes"].setdefault(f"{mode} ({seen_as})", []).append(sc)
            print(f"  {vendor} ({kind}) seen_as={seen_as} run {i + 1}: {secs:.0f}s", flush=True)
    # Claude's raw answers (their reasons can quote sample values): git-ignored, kept for --rescore
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{vendor}.{kind}.json").write_text(json.dumps(raw, indent=1))
    return out


def rescore(vendor, kind, raw_dir):
    """Score saved Claude answers again (e.g. after correcting an answer key): no Claude calls."""
    text, request, key = _load(vendor, kind)
    out = _base(vendor, kind, text, request, key)
    path = raw_dir / f"{vendor}.{kind}.json"
    if not path.exists() and kind == "rows":
        path = raw_dir / f"{vendor}.json"  # saved before input kinds existed
    for r in json.loads(path.read_text()):
        for mode, maps in _modes(r["proposal"], request, text).items():
            sc = score(maps, key)
            sc["seconds"] = r["seconds"]
            out["modes"].setdefault(f"{mode} ({r['seen_as']})", []).append(sc)
    return out


def summarise(runs):
    agg = {}
    for k in ("precision", "recall", "f1", "sub_precision", "sub_recall", "sub_f1"):
        vals = [r[k] for r in runs]
        agg[k] = (statistics.mean(vals), (max(vals) - min(vals)) / 2 if len(vals) > 1 else 0.0)
    for k in ("missed", "wrong", "missed_fields", "wrong_fields"):
        agg[k] = Counter(x for r in runs for x in r[k])
    agg["n"] = len(runs)
    return agg


def report(results, runs_wanted):
    lines = [f"# DPD mapper evaluation, {datetime.now():%Y-%m-%d %H:%M}", "",
             f"Model: `{MODEL}`. Answer keys: `eval/answer_keys/`. Scores are means over the runs "
             "(± half the spread).", ""]
    lines += ["| Vendor | Mode | Runs | Precision | Recall | F1 | Struct-field recall | Struct-field precision |",
              "|---|---|---|---|---|---|---|---|"]

    def pct(v):
        m, spread = v
        return f"{m:.0%}" + (f" ±{spread:.0%}" if spread >= 0.005 else "")

    for res in results:
        for mode, runs in res["modes"].items():
            a = summarise(runs)
            lines.append(f"| {res['vendor']} | {res['input_kind']}: {mode} | {a['n']} | {pct(a['precision'])} | {pct(a['recall'])} | "
                         f"{pct(a['f1'])} | {pct(a['sub_recall'])} | {pct(a['sub_precision'])} |")
    for res in results:
        what = (f"{res['rows_in_file']} rows in the sample file, {res['sample_rows']} sent to Claude"
                if res["input_kind"] == "rows" else "column names, types and nested fields only, no rows")
        lines += ["", f"## {res['vendor']} ({res['input_kind']})", "",
                  f"Input: {res['input']}. {what}, {res['columns']} columns. "
                  f"Answer key: {res['key_pairs']} (DPD column, source column) pairs, "
                  f"{res['key_fields']} struct fields."]
        if res["skipped"]:
            lines += ["", "Key entries not scored (the source column is not in this input):"]
            lines += [f"- {s}" for s in res["skipped"]]
        for mode, runs in res["modes"].items():
            a = summarise(runs)
            n = a["n"]
            lines += ["", f"### {mode}"]
            for label, k in [("Missed (in the key, not proposed)", "missed"),
                             ("Wrong or extra (proposed, not in the key)", "wrong"),
                             ("Missed struct fields", "missed_fields"),
                             ("Wrong struct fields", "wrong_fields")]:
                if a[k]:
                    items = ", ".join(f"`{x}`" + (f" ({c}/{n})" if n > 1 else "") for x, c in a[k].most_common())
                    lines.append(f"- **{label}:** {items}")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vendors", nargs="*")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--seen-as", choices=["hide", "keep", "both"], default="both")
    ap.add_argument("--input", choices=["rows", "schema", "both"], default="both",
                    help="rows: real sample rows (eval/inputs). schema: names and types only (eval/schemas)")
    ap.add_argument("--workers", type=int, default=4, help="vendors evaluated in parallel")
    ap.add_argument("--rescore", metavar="RESULTS_DIR", help="score the saved answers of an earlier run again")
    args = ap.parse_args()
    vendors = args.vendors or sorted(p.stem for p in KEYS.glob("*.json"))
    seen_as_modes = ["hide", "keep"] if args.seen_as == "both" else [args.seen_as]
    kinds = ["rows", "schema"] if args.input == "both" else [args.input]
    out_dir = RESULTS / datetime.now().strftime("%Y%m%d-%H%M%S")

    jobs = []
    for v in vendors:
        if not (KEYS / f"{v}.json").exists():
            print(f"{v}: no answer key in {KEYS}")
            continue
        for kind in kinds:
            if not available(v, kind):
                print(f"{v}: no {kind} input ({'eval/inputs/' + v + '.csv' if kind == 'rows' else 'eval/schemas/' + v + '.json'})")
                continue
            jobs.append((v, kind))

    def run(job):
        v, kind = job
        if args.rescore:
            return rescore(v, kind, Path(args.rescore) / "raw")
        return evaluate(v, kind, args.runs, seen_as_modes, out_dir / "raw")

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        results = [r for r in pool.map(run, jobs) if r]
    if not results:
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "details.json").write_text(json.dumps(results, indent=2))
    md = report(results, args.runs)
    if args.rescore:
        md = md.replace("\n\n", f"\n\nRescored from the saved answers in `{args.rescore}`.\n\n", 1)
    (out_dir / "summary.md").write_text(md)
    print("\n" + md)
    print(f"Written: {out_dir / 'summary.md'} and details.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
