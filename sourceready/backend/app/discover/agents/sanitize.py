"""Last line of defence before anything is kept or shown: no contact data, short quotes only (Chetan's sanitize.py)."""

import re

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Phone-like groups such as 03-1234-5678, (512) 555-0100, +81 3 1234 5678; dates and counts are left alone.
PHONE = re.compile(r"(?:\+\d{1,3}[\s.-]?)?\(?\b\d{2,4}\)?[\s.-]\d{3,4}[\s.-]\d{4}\b")


def _text(s: str, key: str | None = None) -> str:
    s = PHONE.sub("[phone removed]", EMAIL.sub("[email removed]", s))
    if key == "quote":
        words = s.split()
        if len(words) > 15:
            s = " ".join(words[:15]) + "…"
    return s


def clean(obj, key: str | None = None):
    if isinstance(obj, str):
        return _text(obj, key)
    if isinstance(obj, list):
        return [clean(x, key) for x in obj]
    if isinstance(obj, dict):
        return {k: clean(v, k) for k, v in obj.items()}
    return obj
