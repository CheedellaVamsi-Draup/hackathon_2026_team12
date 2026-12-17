"""The first rows of a big .zip or .gz file, without downloading all of it.

A zip keeps its list of files at the end, so we ask the server for small parts: the list, then the start of the
biggest table inside. A 1 GB file costs a few MB. Tables can be CSV, tab-separated or XML.
"""

import csv
import io
import re
import zipfile
import zlib
from collections import Counter
from xml.etree import ElementTree

BLOCK = 1 << 20  # bytes asked for at a time
MOST = 25 << 20  # never read more than this from one file
START = 4 << 20  # how much of the table inside is read
WIDE = 60  # above this many columns, empty and repeated ones are left out
TABLE = re.compile(r"\.(csv|tsv|txt|xml)$", re.I)


class NotReadable(Exception):
    """There is no table inside that we can read. The message is for the person."""


class _Remote(io.RawIOBase):
    """A file on a server, read in parts."""

    def __init__(self, part):
        self.part, self.at, self.used = part, 0, 0
        _, self.size = part(0, 0)

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, offset, whence=0):
        self.at = max(0, offset + (0, self.at, self.size)[whence])
        return self.at

    def readinto(self, buffer):
        if self.at >= self.size:
            return 0
        if self.used >= MOST:
            raise NotReadable("This file is too big to sample.")
        data, _ = self.part(self.at, min(self.at + len(buffer), self.size) - 1)
        buffer[: len(data)] = data
        self.at += len(data)
        self.used += len(data)
        return len(data)


def is_packed(address: str, kind: str = "") -> bool:
    return bool(re.search(r"\.(zip|gz)(\?|#|$)", address, re.I) or re.search(r"zip", kind, re.I))


def first_rows(part, most_rows: int) -> tuple[list[str], list[list[str]], str, int | None]:
    """(columns, rows, what was left out, about how many rows there are). `part(start, end)` gives those bytes and the file's full size."""
    head, _ = part(0, BLOCK - 1)
    if head[:2] == b"\x1f\x8b":
        name, size, data = "data", 0, zlib.decompressobj(31).decompress(head, START)
    elif head[:2] == b"PK":
        name, size, data = _from_zip(part)
    else:
        raise NotReadable("This file is not a zip we can open.")
    text = _decode(data)
    if text.lstrip()[:1] == "<":
        columns, rows, read = _xml(data, most_rows)
    else:
        columns, rows = _table(text, most_rows, whole=len(data) < START)
        read = data.count(b"\n")
    if len(columns) < 2 or not rows:
        raise NotReadable(f"We could not find a table with columns inside {name}.")
    return *_narrow(columns, rows), round(size / len(data) * read) if size and read else None


def _from_zip(part) -> tuple[str, int, bytes]:
    try:
        with zipfile.ZipFile(io.BufferedReader(_Remote(part), BLOCK)) as z:
            inside = [i for i in z.infolist() if TABLE.search(i.filename) and not i.flag_bits & 1]
            if not inside:
                raise NotReadable("There is no CSV, text or XML table inside this zip.")
            biggest = max(inside, key=lambda i: i.file_size)
            # A table can be split over numbered files.
            same = re.sub(r"\d", "", biggest.filename)
            size = sum(i.file_size for i in inside if re.sub(r"\d", "", i.filename) == same)
            with z.open(biggest) as f:
                return biggest.filename, size, f.read(START)
    except (zipfile.BadZipFile, NotImplementedError, zlib.error) as exc:
        raise NotReadable("This zip could not be opened.") from exc


def _decode(data: bytes) -> str:
    try:
        return data[:-4].decode("utf-8-sig") + data[-4:].decode("utf-8", "ignore")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def _table(text: str, most_rows: int, whole: bool) -> tuple[list[str], list[list[str]]]:
    lines = text if whole else text[: text.rfind("\n") + 1]  # the last line may be cut
    reader = csv.reader(io.StringIO(lines), delimiter=max(",\t|;", key=text.split("\n", 1)[0].count))
    columns = [c.strip() for c in next(reader, [])]
    while columns and not columns[-1]:
        columns.pop()
    rows = []
    for row in reader:
        if len(row) >= len(columns):
            rows.append([v.strip() for v in row[: len(columns)]])
        if len(rows) == most_rows:
            break
    return columns, rows


def _xml(data: bytes, most_rows: int) -> tuple[list[str], list[list[str]], int]:
    """One row per record. A record is the outermost element that repeats; nested values become parent_child columns."""
    if b"<!ENTITY" in data[:5000]:
        raise NotReadable("This XML file can't be read safely.")
    parser = ElementTree.XMLPullParser(["start", "end"])
    try:
        parser.feed(data)
    except ElementTree.ParseError:
        pass
    path, done = [], []
    try:
        for event, element in parser.read_events():
            if event == "start":
                path.append(element.tag)
            else:
                done.append((len(path), element.tag, element))
                path.pop()
    except ElementTree.ParseError:
        pass
    often = [(depth, -n, tag) for (depth, tag), n in Counter((d, t) for d, t, _ in done).items() if n >= 5]
    if not often:
        return [], [], 0
    depth, _, tag = min(often)
    found = [e for d, t, e in done if d == depth and t == tag]
    records = [_flat(e) for e in found[:most_rows]]
    columns = list(dict.fromkeys(k for r in records for k in r))
    return columns, [["; ".join(dict.fromkeys(r.get(c, [])))[:300] for c in columns] for r in records], len(found)


def _flat(element, name: str = "") -> dict[str, list[str]]:
    plain = lambda t: t.rsplit("}", 1)[-1]
    out: dict[str, list[str]] = {}
    for key, value in element.attrib.items():
        out.setdefault(f"{name}{plain(key)}", []).append(value.strip())
    if (element.text or "").strip() and name:
        out.setdefault(name[:-1], []).append(element.text.strip())
    for child in element:
        for key, values in _flat(child, f"{plain(child.tag)}_").items():
            out.setdefault(key, []).extend(values)
    return {k: [v for v in vs if v] for k, vs in out.items()}


def _narrow(columns: list[str], rows: list[list[str]]) -> tuple[list[str], list[list[str]], str]:
    """A very wide file keeps the columns that have values, and one of each numbered set (code_1, code_2, ...)."""
    rows = [["" if v == "<UNAVAIL>" else v for v in r] for r in rows]  # how NPPES says a value is hidden
    if len(columns) <= WIDE:
        return columns, rows, ""
    keep, sets = [], set()
    for i, c in enumerate(columns):
        numbered = re.match(r"(.+?)[ _]?\d+$", c)
        if not any(r[i] for r in rows) or (numbered and numbered[1] in sets):
            continue
        if numbered:
            sets.add(numbered[1])
        keep.append(i)
    note = f" It has {len(columns)} columns; we left out the ones that are empty or repeat."
    return [columns[i] for i in keep], [[r[i] for i in keep] for r in rows], note
