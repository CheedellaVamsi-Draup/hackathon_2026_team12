"""Read a source file and describe every column: how full it is and what its values look like.

No AI here. Rows whose value count differs from the header are counted, because their
values would silently land under the wrong column.
"""

import csv
import io
import re
from collections import Counter
from functools import cached_property
from dataclasses import dataclass, field

EMPTY = {"", "na", "n/a", "null", "none", "-", "nan"}
ORG_WORDS = re.compile(
    r"\b(llc|inc|corp|co|company|ltd|lp|llp|pllc|college|school|academy|university|institute|"
    r"center|centre|salon|shop|services?|associates|group|department|hospital|clinic|medical|"
    r"heating|air|electric|towing|mechanical|refrigeration|spa|studio)\b", re.I)
_WORD = r"[A-Za-z][A-Za-z'.\-]*"
SURNAME_FIRST = re.compile(rf"^{_WORD}( {_WORD}){{0,3}}, ?{_WORD}( {_WORD}){{0,3}}$")
PATTERNS = [  # first match wins
    ("email", re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")),
    ("url", re.compile(r"^(https?://|www\.)", re.I)),
    ("date", re.compile(r"^(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})")),
    ("zip", re.compile(r"^\d{5}(-\d{4})?$")),
    ("number", re.compile(r"^-?\d+(\.\d+)?$")),
    ("phone", re.compile(r"^\+?[\d\s().\-]{10,17}$")),
]


def value_kind(value: str) -> str:
    for kind, pattern in PATTERNS:
        if pattern.match(value):
            return kind
    if ORG_WORDS.search(value):
        return "org_name"
    if SURNAME_FIRST.match(value):
        return "person_name"
    if len(value) <= 4 or re.match(r"^(?=.*\d)[A-Za-z0-9\-]+$", value):
        return "code"
    return "text"


@dataclass
class Column:
    name: str
    values: list[str]
    filled: int = 0
    distinct: int = 0
    examples: list[str] = field(default_factory=list)

    def __post_init__(self):
        present = [v for v in self.values if v.lower() not in EMPTY]
        counts = Counter(present)
        self.filled, self.distinct = len(present), len(counts)
        self.examples = [v[:60] for v, _ in counts.most_common(3)]

    @cached_property
    def kinds(self) -> dict[str, float]:
        """Worked out only when asked, because a full file has millions of values."""
        present = [v for v in self.values if v.lower() not in EMPTY]
        return {k: n / len(present) for k, n in Counter(value_kind(v) for v in present).most_common()}

    @property
    def fill(self) -> float:
        return self.filled / len(self.values) if self.values else 0.0

    @property
    def key(self) -> str:
        """The column name in snake case: "MAILING ADDRESS CITY, STATE ZIP" -> mailing_address_..."""
        return re.sub(r"[^a-z0-9]+", "_", self.name.lower()).strip("_")

    def share(self, *kinds: str) -> float:
        return sum(self.kinds.get(k, 0.0) for k in kinds)


@dataclass
class Table:
    columns: list[Column]
    rows: int
    uneven_rows: int
    # Rows in the whole file when only some were kept (read_sample); 0 means all were kept.
    rows_in_file: int = 0


# How many rows the mapping looks at: the rules and the AI both work from these.
ANALYSIS_ROWS = 30


def pick_rows(fullness: list[int], size: int = ANALYSIS_ROWS) -> list[int]:
    """Which rows to look at, in file order, given how many values each row has. Half are the
    fullest rows, so every column shows what it can hold; half are spread evenly through the
    file, so ordinary rows are seen too. Fullest rows alone can mislead: in a licence file they
    are the businesses, which have an address and phone filled in, though most rows are people."""
    by_fullness = sorted(range(len(fullness)), key=lambda i: -fullness[i])
    picked = by_fullness[: (size + 1) // 2]
    taken = set(picked)
    spread = size - len(picked)
    if spread and fullness:
        step = len(fullness) / spread
        for k in range(spread):
            i = int(k * step + step / 2)  # the middle of each slice of the file
            while i in taken and i + 1 < len(fullness):
                i += 1
            if i not in taken:
                picked.append(i)
                taken.add(i)
    for i in by_fullness:  # a short file: top up with the next fullest
        if len(picked) >= min(size, len(fullness)):
            break
        if i not in taken:
            picked.append(i)
            taken.add(i)
    return sorted(picked)


def _reader(text: str):
    """A CSV reader on the text, with the delimiter guessed from the header line."""
    text = text.lstrip("﻿")
    first = text.split("\n", 1)[0]
    delimiter = max(",\t|;", key=first.count)
    return csv.reader(io.StringIO(text), delimiter=delimiter)


def _header(reader) -> list[str]:
    header = [h.strip() for h in next(reader, [])]
    if not any(header):
        raise ValueError("The file has no header row.")
    if len(set(header)) != len(header):
        raise ValueError("Two columns have the same name.")
    return header


def read_sample(text: str, size: int = ANALYSIS_ROWS) -> Table:
    """`size` rows picked from the whole file (see pick_rows). Every row is counted, and checked
    for a value count that differs from the header, but only the picked rows are kept."""
    reader = _reader(text)
    header = _header(reader)
    fullness: list[int] = []
    uneven = 0
    for row in reader:
        if not any(v.strip() for v in row):
            continue
        fullness.append(sum(bool(v.strip()) for v in row))
        uneven += len(row) != len(header)
    if not fullness:
        raise ValueError("The file has a header but no rows.")

    keep = set(pick_rows(fullness, size))
    data: list[list[str]] = [[] for _ in header]
    reader = _reader(text)
    next(reader)
    i = 0
    for row in reader:
        if not any(v.strip() for v in row):
            continue
        if i in keep:
            for j in range(len(header)):
                data[j].append(row[j].strip() if j < len(row) else "")
        i += 1
    return Table([Column(h, v) for h, v in zip(header, data)], len(keep), uneven, rows_in_file=len(fullness))


def read_table(text: str, max_rows: int = 50_000) -> Table:
    reader = _reader(text)
    header = _header(reader)
    data: list[list[str]] = [[] for _ in header]
    rows = uneven = 0
    for row in reader:
        if not any(v.strip() for v in row):
            continue
        if rows == max_rows:
            break
        rows += 1
        if len(row) != len(header):
            uneven += 1
        for i in range(len(header)):
            data[i].append(row[i].strip() if i < len(row) else "")
    if not rows:
        raise ValueError("The file has a header but no rows.")
    return Table([Column(h, v) for h, v in zip(header, data)], rows, uneven)
