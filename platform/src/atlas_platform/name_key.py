"""One place-name matcher for area, city and state names; the TypeScript twin is web/lib/name-key.ts and both are
tested against the same vectors (shared/name_key_vectors.json). Tiers: exact | folded (safe to join data) | review
(a candidate for a person, never auto-linked) | none. See the TS file for the rationale."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from typing import Literal

Match = Literal["exact", "folded", "review", "none"]
_GENERIC = {"village", "gam", "gaam", "gaon", "city", "town", "nagar-palika"}


def _plain(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()
    s = re.sub(r"\(.*?\)|\bdraft\b.*$", " ", s)
    return s.replace("&", " and ")


def exact_key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _plain(s))


def fold_key(s: str) -> str:
    words = [w for w in re.split(r"[^a-z0-9]+", _plain(s)) if w]
    kept = [w for w in words if w not in _GENERIC]
    base = "".join(kept or words)
    base = base.replace("w", "v").replace("ph", "f")
    base = re.sub(r"(.)h", lambda m: m.group(0) if m.group(1) in "sc" else m.group(1), base).replace("h", "")
    base = re.sub(r"(aa|ee|oo|ii|uu)", lambda m: m.group(0)[0], base)
    base = re.sub(r"y(?=a|$)", "i", base)
    return re.sub(r"(.)\1+", r"\1", base)


def _skeleton(k: str) -> str:
    return k[:1] + re.sub(r"[aeiou]", "", k[1:])


def _one_edit(a: str, b: str) -> bool:
    if abs(len(a) - len(b)) > 1 or a == b:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    if len(a) == len(b):
        return a[i + 1 :] == b[i + 1 :] or (a[i : i + 2] == b[i : i + 2][::-1] and a[i + 2 :] == b[i + 2 :])
    s, l = (a, b) if len(a) < len(b) else (b, a)
    return s[i:] == l[i + 1 :]


def match_name(a: str, b: str) -> Match:
    ea, eb = exact_key(a), exact_key(b)
    if not ea or not eb:
        return "none"
    if ea == eb:
        return "exact"
    fa, fb = fold_key(a), fold_key(b)
    if fa == fb:
        return "folded"
    sk = _skeleton(fa) == _skeleton(fb)
    if sk and len(fa) >= 5 and len(fb) >= 5 and abs(len(fa) - len(fb)) <= 1:
        return "folded"
    if len(fa) >= 4 and len(fb) >= 4 and (sk or (len(fa) >= 5 and _one_edit(fa, fb))):
        return "review"
    return "none"


def find_name[T](name: str, items: Sequence[T], name_of: Callable[[T], str]) -> tuple[T, Match] | None:
    """The single exact (else single folded) candidate; ambiguity or a mere review match returns None."""
    for want in ("exact", "folded"):
        hits = [i for i in items if match_name(name, name_of(i)) == want]
        if len(hits) == 1:
            return hits[0], want  # type: ignore[return-value]
        if len(hits) > 1:
            return None
    return None


def review_candidates[T](name: str, items: Sequence[T], name_of: Callable[[T], str]) -> list[T]:
    return [i for i in items if match_name(name, name_of(i)) == "review"]
