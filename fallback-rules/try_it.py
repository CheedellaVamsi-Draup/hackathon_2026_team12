"""python3 try_it.py [file.csv] : map a CSV with the fallback rules. Needs only Python 3.12."""
import sys
from pathlib import Path

from fallback_rules.engine import map_table
from fallback_rules.profiler import read_table

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("sample_invented_people.csv")
result = map_table(read_table(path.read_text(encoding="utf-8", errors="replace")))
for c in result["columns"]:
    print(f"{c['decision']:6} {c['confidence']:6} {c['source_column'][:38]:38} {', '.join(c['targets'])}")
print(result["summary"], "missing:", result["missing_core"], "key:", result["unique_key"])
