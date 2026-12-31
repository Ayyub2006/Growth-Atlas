"""Contact redaction. Emails, Indian phone numbers, PAN and Aadhaar-style IDs never reach disk unless a vault allows it.

Known tradeoff: a bare 10-digit number starting 6-9 is treated as a mobile number,
so an unusually large integer price can be redacted. Privacy wins over that.
"""

from __future__ import annotations

import math
import re
import sys
import unicodedata
from dataclasses import dataclass
from decimal import Decimal


def _digit_classes() -> tuple[str, str]:
    """Regex classes for every decimal digit in the BMP, and the 6-9 lead digits of each script."""
    digits = [cp for cp in range(sys.maxunicode + 1) if unicodedata.category(chr(cp)) == "Nd"]
    ranges, start = [], digits[0]
    for previous, current in zip(digits, [*digits[1:], None], strict=True):
        if current != previous + 1:
            ranges.append(f"{chr(start)}-{chr(previous)}" if previous != start else chr(start))
            start = current
    zeros = [cp for cp in digits if unicodedata.digit(chr(cp)) == 0]
    return "".join(ranges), "".join(f"{chr(z + 6)}-{chr(z + 9)}" for z in zeros)


DIGIT, MOBILE_LEAD = _digit_classes()
PLUS = r"(?:\+|\\u002[bB])"

PAN = re.compile(
    rf"(?<![A-Za-z0-9{DIGIT}])[A-Za-z]{{5}}[{DIGIT}]{{4}}[A-Za-z](?![A-Za-z0-9{DIGIT}])"
)
AADHAAR = re.compile(
    rf"(?<![{DIGIT}.])[{DIGIT}]{{4}}(?:[ \-]?[{DIGIT}]{{4}}){{2}}(?![{DIGIT}]|\.[{DIGIT}])"
)
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")
MOBILE = re.compile(
    rf"(?<![{DIGIT}])(?:{PLUS}?91[\s\-.]*|0)?[{MOBILE_LEAD}][{DIGIT}]{{4}}[\s\-.]?[{DIGIT}]{{5}}"
    rf"(?![{DIGIT}])"
)
SPLIT_SEPARATOR = r"(?:[\s\-.()]|<[^>]{1,60}>)*"
SPLIT_MOBILE = re.compile(
    rf"(?<![{DIGIT}])[{MOBILE_LEAD}](?:{SPLIT_SEPARATOR}[{DIGIT}]){{9}}(?![{DIGIT}])"
)
LANDLINE = re.compile(
    rf"(?<![{DIGIT}])\(?0[{DIGIT}]{{2,4}}\)?[\s\-.]*[{DIGIT}]{{2,4}}[\s\-.]?[{DIGIT}]{{4,6}}"
    rf"(?![{DIGIT}])"
)


OBFUSCATED_EMAIL = re.compile(
    r"[A-Za-z0-9._%+\-]+\s*[\[({]\s*at\s*[\])}]\s*[A-Za-z0-9\-]+"
    r"(?:\s*[\[({]\s*dot\s*[\])}]\s*[A-Za-z0-9\-]+)+",
    re.IGNORECASE,
)
ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"))
FULLWIDTH = {**{0xFF10 + i: ord("0") + i for i in range(10)}, 0xFF20: ord("@")}
SAFE_CHARS = set("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz@.+-_")
NAMED_ENTITIES = {"&commat;": "@", "&period;": ".", "&plus;": "+"}
ESCAPES = re.compile(
    r"&#(?P<dec>\d+);?|&#[xX](?P<hex>[0-9a-fA-F]+);?|\\u(?P<u>[0-9a-fA-F]{4})"
    r"|\\x(?P<x>[0-9a-fA-F]{2})|%(?P<pct>[0-9a-fA-F]{2})"
)


_BASES = (("dec", 10, 7), ("hex", 16, 6), ("u", 16, 4), ("x", 16, 2), ("pct", 16, 2))


def _decode_escape(match: re.Match) -> str:
    """Decode the WHOLE digit run. Anything out of range stays untouched, never half-decoded."""
    for group, base, max_digits in _BASES:
        digits = match.group(group)
        if digits is None:
            continue
        significant = digits.lstrip("0") or "0"
        if len(significant) > max_digits:
            return match.group(0)
        code = int(significant, base)
        char = chr(code) if 0 < code <= 0x10FFFF else ""
        return char if char in SAFE_CHARS else match.group(0)
    return match.group(0)


def _normalise(text: str) -> str:
    """Decode only escapes of characters that contact details are made of.

    Anything else (for example &lt; or %3C) is left exactly as it was, so markup is never created.
    """
    text = text.translate(ZERO_WIDTH).translate(FULLWIDTH)
    for entity, char in NAMED_ENTITIES.items():
        text = text.replace(entity, char)
    return ESCAPES.sub(_decode_escape, text)


@dataclass(frozen=True)
class Contact:
    kind: str
    value: str


def _redact_aadhaar(text: str, replace) -> str:
    """Replace Aadhaar-shaped numbers (never starting with 0 or 1). A rejected candidate must not swallow the
    characters of a real number right after it, so the search restarts one character on after a rejection."""
    out, pos, last = [], 0, 0
    while match := AADHAAR.search(text, pos):
        first = next(str(unicodedata.decimal(c)) for c in match.group(0) if c.isdecimal())
        if first in "23456789":
            out.append(text[last : match.start()])
            out.append(replace(match))
            pos = last = match.end()
        else:
            pos = match.start() + 1
    out.append(text[last:])
    return "".join(out)


def _scrub(text: str, replacer) -> str:
    """One pass of every contact pattern over `text` exactly as given (no decoding)."""
    text = OBFUSCATED_EMAIL.sub(replacer("email"), text)
    text = EMAIL.sub(replacer("email"), text)
    text = MOBILE.sub(replacer("phone"), text)
    text = SPLIT_MOBILE.sub(replacer("phone"), text)
    text = LANDLINE.sub(replacer("phone"), text)
    text = PAN.sub(replacer("pan"), text)
    return _redact_aadhaar(text, replacer("id"))


def _digit_runs(joined: str) -> set[str]:
    """Every maximal run of digits in `joined`, as a set: `\\d+` draws exactly the boundary the search it replaces
    used (`(?<!\\d){digits}(?!\\d)`), so a candidate's digits are visible exactly when they equal one whole run, not
    when they merely occur inside one. One pass, one set, however many candidates check against it (ERR-022/ERR-023
    follow-up: the earlier sliding-window version built one entry per character position, using `str.isdigit` which
    disagrees with `\\d` on some Unicode digits and costing memory proportional to the text length)."""
    return set(re.findall(r"\d+", joined))


def _remnant_visible(
    contact: Contact,
    result: str,
    joined: str | None = None,
    cache: dict | None = None,
) -> bool:
    """True when a phone or e-mail seen only in the written form still shows in `result`, so the cell cannot be kept as it is.

    Phone: all of its digits appear as one number in the result (not inside a longer run of digits), where digits separated only by spaces, dots,
    dashes, brackets or plus signs count as a row. Digits scattered through other text (a big web page) are not a number. E-mail: the whole
    address, or its local part directly before an "@". Other kinds are not checked.

    `cache` (shared across many calls for the same `result`, keyed "digit_runs" / "lowered") turns the per-call cost
    from proportional to `len(result)` into a one-off, however many candidates are checked against it.
    """
    value = _normalise(contact.value)
    if contact.kind == "phone":
        digits = re.sub(r"\D", "", value)
        if (
            not digits
        ):  # nothing to compare: the contact cannot be shown to be gone, so keep failing closed
            return True
        joined = joined if joined is not None else re.sub(r"(?<=\d)[\s.\-()+]+(?=\d)", "", result)
        if cache is not None:
            if (
                "digit_runs" not in cache
            ):  # setdefault would build the (expensive) default every call
                cache["digit_runs"] = _digit_runs(joined)
            return digits in cache["digit_runs"]
        return re.search(rf"(?<!\d){digits}(?!\d)", joined) is not None
    if contact.kind == "email":
        if cache is not None:
            if "lowered" not in cache:
                cache["lowered"] = result.lower()
            lowered = cache["lowered"]
        else:
            lowered = result.lower()
        local = value.split("@")[0].lower()
        return value.lower() in lowered or (len(local) >= 3 and f"{local}@" in lowered)
    return False


def _mask_longest(text: str, spellings: dict[str, Contact]) -> tuple[str, set[str]]:
    """Replace every occurrence of any key in `spellings` with its `[REDACTED:kind]` token: at each position, the
    longest spelling starting there wins (matching what a regex alternation sorted longest-first would do), matches
    never overlap, and the scan is one left-to-right pass over the text.

    A trie of the spellings keeps this O(len(text) x longest spelling) rather than O(len(text) x count of spellings):
    a regex built from thousands of literal alternatives scales with the count (ERR-022 follow-up: a real listing
    page with that many numeric look-alikes took minutes to redact), but spellings themselves stay short (phone and
    e-mail patterns, at most a few dozen characters), so this stays fast at any volume.

    Returns the masked text and the set of spelling values actually found (their `Contact.value`, i.e. the written
    form as first seen, not the matched spelling variant).
    """
    if not spellings:
        return text, set()
    trie: dict = {}
    for spelling in spellings:
        node = trie
        for ch in spelling:
            node = node.setdefault(ch, {})
        node[None] = spelling  # end-of-spelling marker
    pieces: list[str] = []
    found: set[str] = set()
    start = 0
    pos, n = 0, len(text)
    while pos < n:
        node, j, last = trie, pos, None
        while j < n and text[j] in node:
            node = node[text[j]]
            j += 1
            if None in node:
                last = (j, node[None])
        if last is None:
            pos += 1
            continue
        end, spelling = last
        contact = spellings[spelling]
        pieces.append(text[start:pos])
        pieces.append(f"[REDACTED:{contact.kind}]")
        found.add(contact.value)
        start = pos = end  # no overlap: resume scanning right after the match
    pieces.append(text[start:])
    return "".join(pieces), found


def _both_views(raw: str, scrub) -> tuple[str, list[Contact]]:
    """Run `scrub` on the decoded text (the main result) and on the text as written, then mask any contact only the written form revealed.

    Decoding can hide a contact ("9876543210&#53;" is a mobile number as written but eleven digits once decoded), and matching the written
    form first can damage text that decoding needs (a long entity of zeros looks like an ID). So both views are scanned separately; the
    decoded result is the output, and each distinct contact found in the written form is masked in it, in its written and its decoded
    spelling. A phone or e-mail found only in the written form that cannot be located in the result but whose digits (or local part) still show
    makes the whole cell redacted, whatever else was masked: when the two views disagree and the spot is unknown, privacy wins.
    """
    found: dict[str, Contact] = {}

    def collect(kind: str):
        def _sub(match: re.Match) -> str:
            found.setdefault(match.group(0), Contact(kind, match.group(0)))
            return match.group(0)

        return _sub

    scrub(raw, collect)  # written view: only collected, never used as output
    contacts: list[Contact] = []

    def replacer(kind: str):
        def _sub(match: re.Match) -> str:
            contacts.append(Contact(kind, match.group(0)))
            return f"[REDACTED:{kind}]"

        return _sub

    result = scrub(_normalise(raw), replacer)
    spellings: dict[str, Contact] = {}
    for value, contact in found.items():
        for spelling in {value, _normalise(value)}:
            if spelling:
                spellings.setdefault(spelling, contact)
    result, matched = _mask_longest(
        result, spellings
    )  # one linear pass, however many spellings (ERR-022 follow-up)
    joined = None
    cache: dict = {}
    for value, contact in found.items():
        if value in matched or _normalise(value) in matched:
            contacts.append(contact)
            continue
        if joined is None:
            joined = re.sub(r"(?<=\d)[\s.\-()+]+(?=\d)", "", result)
        if _remnant_visible(
            contact, result, joined, cache
        ):  # decided per contact: another contact being masked proves nothing about this one
            return f"[REDACTED:{contact.kind}]", [*contacts, contact]
    return result, contacts


def redact_contacts(text: str) -> tuple[str, list[Contact]]:
    return _both_views(text, _scrub)


def redact_fields(value):
    """Redact every string inside parsed fields (after HTML/XML/JSON decoding). Returns a copy."""
    if isinstance(value, str):
        return redact_contacts(value.replace("\x00", ""))[0]
    if isinstance(value, dict):
        return {redact_fields(key): redact_fields(item) for key, item in value.items()}
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float | Decimal):
        return _redact_number(value)
    if isinstance(value, list | tuple):
        return [redact_fields(item) for item in value]
    return value


def _redact_number(value):
    """A phone number can hide as an int, a float (9825012345.0) or a Decimal."""
    candidates = [str(value)]
    try:
        if not (isinstance(value, float) and not math.isfinite(value)) and value == int(value):
            candidates.append(str(int(value)))
    except (ValueError, OverflowError, ArithmeticError):
        pass
    for text in candidates:
        _, contacts = redact_contacts(text)
        if contacts:
            return f"[REDACTED:{contacts[0].kind}]"
    return value


def _scrub_kinds(kinds: set[str]):
    def scrub(text: str, replacer) -> str:
        if "email" in kinds:
            text = OBFUSCATED_EMAIL.sub(replacer("email"), EMAIL.sub(replacer("email"), text))
        if "phone" in kinds:
            text = LANDLINE.sub(
                replacer("phone"),
                SPLIT_MOBILE.sub(replacer("phone"), MOBILE.sub(replacer("phone"), text)),
            )
        return text

    return scrub


def _redact_kinds(text: str, kinds: set[str]) -> tuple[str, dict[str, int]]:
    """Mask only the requested kinds ("email", "phone"), scanning both the written and the decoded form like redact_contacts.

    A cell with no contact comes back exactly as given.
    """
    cleaned, contacts = _both_views(text, _scrub_kinds(kinds))
    counts: dict[str, int] = {}
    for contact in contacts:
        counts[contact.kind] = counts.get(contact.kind, 0) + 1
    return (cleaned, counts) if counts else (text, counts)


def contains_contact(text: str, kinds: tuple[str, ...] = ("email", "phone")) -> bool:
    """True when the text holds an e-mail address or phone number in its written or its decoded form (the same scan as redact_csv)."""
    return bool(_both_views(text, _scrub_kinds(set(kinds)))[1])


def mask_contacts(text: str, kinds: tuple[str, ...] = ("email", "phone")) -> str:
    """The text with e-mail addresses and phone numbers replaced by [REDACTED:kind]; unchanged when there is none."""
    return _redact_kinds(text, set(kinds))[0]


def redact_csv(src, dst, rules: dict[str, set[str]]) -> dict[str, int]:
    """Mask contacts in the named text columns of a CSV file and return how many were removed per kind.

    `rules` maps a column name to the kinds to mask there. Every other column and every cell without a contact is kept byte for byte:
    ids, URLs and numbers are never touched, so a large price or an index value can never be mistaken for a phone number. When nothing
    is found `dst` is not written and the result is empty.
    """
    import csv
    from collections import Counter
    from pathlib import Path

    csv.field_size_limit(10**9)
    totals: Counter[str] = Counter()
    with Path(src).open(newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    columns = (
        {index: rules[name] for index, name in enumerate(rows[0]) if name in rules} if rows else {}
    )
    for row in rows[1:]:
        for index, kinds in columns.items():
            if index < len(row) and row[index]:
                cleaned, counts = _redact_kinds(row[index], kinds)
                if counts:
                    row[index] = cleaned
                    totals.update(counts)
    if totals:
        with Path(dst).open("w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows(rows)
    return dict(totals)
