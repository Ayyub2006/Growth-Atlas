"""Profile a delivered CSV: column types from ALL values, null shares, unique (key-candidate) columns, join-key shapes and privacy flags.

Pure and offline (no database). The result decides how a table is typed, whether it can be merged and which contract owns it.
"""

import csv
import json
import re
import sys
from pathlib import Path

csv.field_size_limit(sys.maxsize)

_INT = re.compile(r"^-?\d+$")
_NUM = re.compile(r"^-?\d+(\.\d+)?([eE][-+]?\d+)?$")
_BOOL = {"true", "false", "t", "f"}
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TS = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?(\.\d+)?(Z|[-+]\d{2}(:?\d{2})?)?$")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_MOBILE = re.compile(r"(?<![\w.])(?:\+?91[- ]?)?[6-9]\d{9}(?![\w])")
_MOBILE_ONLY = re.compile(
    r"^(?:\+?91[- ]?)?[6-9]\d{9}$"
)  # a bare number shaped like an Indian mobile
_REG_NO = re.compile(r"^PR/GJ/")
_PRIVATE_NAME = re.compile(
    r"(^|_)(seller|owner|broker|agent|phone|mobile|email|contact|pan|aadhaar|aadhar)(_|$)",
    re.IGNORECASE,
)
_NOT_PRIVATE_SUFFIX = re.compile(
    r"_(type|redacted|flag|count|status|present|available|source|kind)$", re.IGNORECASE
)  # a category or a redaction marker, not the data itself
_HASH = re.compile(r"^[0-9a-fA-F]{24,}$")
_URL = re.compile(r"^https?://", re.IGNORECASE)
INT_MAX = 9_223_372_036_854_775_807


def _is_json(v: str) -> bool:
    if not v or v[0] not in "{[":
        return False
    try:
        json.loads(v)
        return True
    except ValueError:
        return False


class TypeState:
    """Streams every value of a column through the type tests, so the final type is true for ALL rows (a late bad value flips it to text)."""

    __slots__ = ("bool_", "date", "int_", "json", "n", "num", "ts")

    def __init__(self) -> None:
        self.n = 0
        self.int_ = self.num = self.bool_ = self.date = self.ts = self.json = True

    def add(self, raw: str) -> None:
        v = raw.strip() if raw is not None else ""
        if not v:
            return
        self.n += 1
        if self.int_:
            digits = v.lstrip("-")
            self.int_ = (
                bool(_INT.match(v))
                and abs(int(v)) <= INT_MAX
                and not (len(digits) > 1 and digits.startswith("0"))
            )
        if self.num:
            self.num = bool(_NUM.match(v))
        if self.bool_:
            self.bool_ = v.lower() in _BOOL
        if self.date:
            self.date = bool(_DATE.match(v))
        if self.ts:
            self.ts = bool(_TS.match(v))
        if self.json:
            self.json = _is_json(v)

    def result(self) -> str:
        if self.n == 0:
            return "text"
        for flag, name in (
            (self.int_, "bigint"),
            (self.num, "numeric"),
            (self.bool_, "boolean"),
            (self.date, "date"),
            (self.ts, "timestamptz"),
            (self.json, "jsonb"),
        ):
            if flag:
                return name
        return "text"


def infer_type(values: list[str]) -> str:
    """The narrowest Postgres type that holds EVERY non-empty value; text when nothing narrower fits (or nothing to infer from)."""
    st = TypeState()
    for v in values:
        st.add(v)
    return st.result()


def profile_csv(path: Path | str) -> dict:
    """Read the whole file once, EVERY row (types and privacy are never sampled). Returns rows, per-column facts, key candidates, join keys and privacy flags."""
    with open(path, newline="", encoding="utf-8", errors="replace") as fh:
        reader = csv.reader(fh)
        header = next(reader, [])
        cols = [
            [] for _ in header
        ]  # only the first rows, kept as display samples and for join-key shape
        states = [TypeState() for _ in header]
        distinct = [set() for _ in header]
        nulls = [0] * len(header)
        pii: list[set] = [set() for _ in header]
        rows = 0
        for row in reader:
            rows += 1
            for i in range(len(header)):
                v = row[i] if i < len(row) else ""
                if v == "":
                    nulls[i] += 1
                    continue
                if len(distinct[i]) <= rows:
                    distinct[i].add(v)
                states[i].add(v)  # EVERY row decides the type
                if rows <= 5000:
                    cols[i].append(v)
                # EVERY row is scanned; strings shorter than 10 characters cannot hold a mobile number and need an "@" to be an e-mail
                if (
                    (len(v) >= 10 or "@" in v)
                    and len(v) < 4000
                    and not _URL.match(v)
                    and not _HASH.match(v)
                ):
                    if _EMAIL.search(v):
                        pii[i].add("email_in_text")
                    if _MOBILE.search(v) and not _NUM.match(v.strip()):
                        pii[i].add("mobile_in_text")
                    elif _MOBILE_ONLY.fullmatch(v.strip()):
                        pii[i].add(
                            "possible_mobile_numeric"
                        )  # advisory: may be a real numeric id; a contract (pii_reviewed) or a reviewer clears it
    columns = []
    for i, name in enumerate(header):
        flags = sorted(pii[i])
        if _PRIVATE_NAME.search(name) and not _NOT_PRIVATE_SUFFIX.search(name):
            flags = ["private_column_name", *flags]
        nonnull = rows - nulls[i]
        columns.append(
            {
                "name": name,
                "type": states[i].result(),
                "null_pct": (nulls[i] / rows * 100) if rows else 0.0,
                "distinct": len(distinct[i]),
                "unique": bool(rows) and nonnull == rows and len(distinct[i]) == rows,
                "pii": flags,
                "samples": cols[i][:3],
            }
        )
    join_keys = [
        c["name"]
        for c, vals in zip(columns, cols, strict=True)
        if vals
        and sum(1 for v in vals[:200] if _REG_NO.match(v)) >= max(1, min(len(vals), 200) // 2)
    ]
    return {
        "rows": rows,
        "columns": columns,
        "key_candidates": [c["name"] for c in columns if c["unique"]],
        "join_keys": join_keys,
        "pii_columns": [c["name"] for c in columns if c["pii"]],
    }
