"""python -m tests.run_tdlr [file.csv] : map the Texas sample and compare with our hand-made mapping."""
import sys
from pathlib import Path
from app.mapping.engine import map_table
from app.mapping.profiler import read_table

# From the hand-made TDLR mapping (draup_etl#1884). Every other column is unused there. The hand
# mapping also fills title from LICENSE TYPE; we keep one target per column, the better fit.
ANSWER = {"LICENSE TYPE": {"certification.name"}, "LICENSE NUMBER": {"certification.licenseNumber"},
          "LICENSE EXPIRATION DATE": {"certification.endDate"}, "NAME": {"fullName"},
          "BUSINESS NAME": {"currentPositions.companyName"}, "BUSINESS COUNTY": {"location"}}

def show(result, answer):
    right = asked = 0
    for c in result["columns"]:
        # A column with no target is right when the hand mapping doesn't use it either. A target
        # we're unsure of (confidence "none") goes to a person.
        unsure = c["decision"] == "mapped" and c["confidence"] == "none"
        ok = set(c["targets"]) == answer.get(c["source_column"], set()) and not unsure
        review = not ok and (unsure or c["decision"] == "left_to_decide")
        right += ok
        asked += review
        print(f"{'ASK' if review else 'ok ' if ok else 'BAD'} {c['source_column'][:36]:36} {c['decision']:14} {c['confidence']:6} {', '.join(c['targets'])}\n      {c['reason']}")
        for line in [c["how"], *c["warnings"]]:
            if line: print("      >", line)
    print({k: result[k] for k in ("summary", "missing_core", "unique_key", "warnings", "needs_ai")})
    total = len(result["columns"])
    print(f"{right} right, {total - right - asked} wrong, {asked} left for AI or a person, of {total}")
    return right

if __name__ == "__main__":
    default = Path(__file__).parents[1] / "app/samples/tdlr_sample.csv"
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else default
    show(map_table(read_table(path.read_text(encoding="utf-8", errors="replace"))), ANSWER)
