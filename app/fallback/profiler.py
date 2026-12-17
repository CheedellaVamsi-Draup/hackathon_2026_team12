"""Read a source file and describe every column: how full it is and what its values look like.

No AI here. Rows whose value count differs from the header are counted, because their
values would silently land under the wrong column.
"""

import csv
import io
import sys
import json
import re
from collections import Counter
from dataclasses import dataclass, field

# Real records can hold large JSON cells (job history, publications): lift csv's 128 KB limit.
csv.field_size_limit(sys.maxsize)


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
    # Added in this project: a cell holding a JSON list or object (a nested field exported to
    # CSV) is "json", so no flat rule maps it.
    if value[:1] in "[{" and value[-1:] in "]}":
        try:
            json.loads(value)
            return "json"
        except ValueError:
            pass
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
    kinds: dict[str, float] = field(default_factory=dict)
    examples: list[str] = field(default_factory=list)

    def __post_init__(self):
        present = [v for v in self.values if v.lower() not in EMPTY]
        counts = Counter(present)
        self.filled, self.distinct = len(present), len(counts)
        self.examples = [v[:60] for v, _ in counts.most_common(3)]
        kinds = Counter(value_kind(v) for v in present)
        self.kinds = {k: n / len(present) for k, n in kinds.most_common()}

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


def read_table(text: str, max_rows: int = 50_000) -> Table:
    text = text.lstrip("﻿")
    first = text.split("\n", 1)[0]
    delimiter = max(",\t|;", key=first.count)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    header = [h.strip() for h in next(reader, [])]
    if not any(header):
        raise ValueError("The file has no header row.")
    if len(set(header)) != len(header):
        raise ValueError("Two columns have the same name.")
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
