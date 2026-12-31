"""Staging of listing files (migration 0045): typed rows, source-specific identity, flags. Reads raw, writes stage; never drops a row.

Identity (the fact layer merges by identity_key; price and area-basis never enter it, so a price change is the same listing):
- MagicBricks: one listing per native id and listing type.
- SquareYards: the native id is a PROJECT id (e.g. 313143 holds five unit variants), so project cards key on (project id, BHK, area_card_sqft, property type: a villa and an apartment of the same size are different offers);
  resale links end in the listing id; rows with no native id take the project id from the link; the content hash (never price) is the last resort.
- IndiaProperty and PropTiger: native id.
"""

import hashlib
import json
import re

import psycopg

_PROJECT = re.compile(r"/(\d+)/project/?$")
_RESALE = re.compile(r"/(\d+)/?$")
_CORRIDOR = re.compile(
    r"\b(highway|road|circle|chowk|cross ?roads?|bridge|ring road)\b", re.IGNORECASE
)
_HEAD = re.compile(r"^(.*?)\b(?:for|on)\s+(?:sale|rent|lease)\b", re.IGNORECASE)
_TITLE_TYPES = (
    ("flat", re.compile(r"\b(flat|apartment|studio)s?\b", re.IGNORECASE)),
    (
        "house",
        re.compile(
            r"\b(villa|bungalow|row ?house|independent house|house|penthouse|farm ?house)s?\b",
            re.IGNORECASE,
        ),
    ),
    ("plot", re.compile(r"\b(plot|land)s?\b", re.IGNORECASE)),
)
_FAMILY = {
    "magicbricks": "magicbricks",
    "squareyards": "squareyards",
    "proptiger": "proptiger",
    "indiaproperty": "indiaproperty",
}
_SHORT = {"magicbricks": "mb", "squareyards": "sy", "proptiger": "pt", "indiaproperty": "ip"}


def _num(value):
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


def _norm(text):
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


_BHK = re.compile(r"\b(\d+)\+?\s*BHK\b", re.IGNORECASE)


def title_bhk(title: str | None) -> str | None:
    """The bedroom count the title states ("2 BHK Flat ..." -> "2"); the Mac's bhk column is blank on MagicBricks."""
    found = _BHK.search(title or "")
    return found.group(1) if found else None


def title_ptype(title: str | None) -> str | None:
    """flat | house | plot from the HEAD of a listing title only (the text before "for Sale"/"for Rent"), else None.

    Words after "in" are the locality ("Savsar Plot", "Kayaji plot street") and never decide the type; a head naming two types gives None.
    """
    head = _HEAD.match(title or "")
    text = head.group(1) if head else ""
    found = {name for name, pattern in _TITLE_TYPES if pattern.search(text)}
    return next(iter(found)) if len(found) == 1 else None


def _family(source_id: str) -> str | None:
    for prefix, family in _FAMILY.items():
        if (source_id or "").startswith(prefix):
            return family
    return None


def identity(family: str, listing_type: str, d: dict) -> tuple[str, str, list[str]]:
    """(identity_key, method, flags) for one source row."""
    native = (d.get("listing_id_native") or "").strip()
    short = _SHORT[family]
    if family == "squareyards":
        try:
            link = json.loads(d.get("raw") or "{}").get("link", "") or ""
        except ValueError:
            link = ""
        variant = (
            f"|{d.get('bhk') or ''}|{d.get('area_card_sqft') or ''}|{_norm(d.get('property_type'))}"
        )
        project = _PROJECT.search(link)
        if project:
            return f"sy:p:{project.group(1)}{variant}", ("native" if native else "link_project"), []
        resale = _RESALE.search(link)
        if resale and native == resale.group(1):
            return f"sy:r:{resale.group(1)}", "native", []
        if native:
            return f"sy:n:{native}{variant}", "native", []
        if resale:
            return f"sy:r:{resale.group(1)}", "link_resale", []
    elif native:
        return (
            (
                f"{short}:{listing_type}:{native}"
                if family == "magicbricks"
                else f"{short}:{native}"
            ),
            "native",
            [],
        )
    basis = "|".join(
        _norm(d.get(k)) for k in ("title", "locality", "bhk", "area_card_sqft")
    )  # never price
    digest = hashlib.sha1(basis.encode()).hexdigest()[:16]
    return f"{short}:fb:{digest}", "content_hash", ["identity_fallback"]


def link_quality(family: str, raw_json: str | None) -> str:
    """direct = a link to one listing's own page; project = a project page; none = no usable link (provenance, not identity)."""
    try:
        link = json.loads(raw_json or "{}").get("link", "") or ""
    except ValueError:
        link = ""
    if not link:
        return "none"
    if family == "magicbricks":
        return "direct" if "/propertyDetails/" in link else "none"
    if family == "squareyards":
        if _PROJECT.search(link):
            return "project"
        return "direct" if _RESALE.search(link) else "none"
    if family == "proptiger":
        return "project"
    return "direct"  # indiaproperty: the link carries the listing id


def stage_batch(conn: psycopg.Connection, batch_id: int) -> dict:
    """Stage one landed listing file. Idempotent: a batch already staged changes nothing."""
    batch = conn.execute("SELECT file_name FROM raw.file_batch WHERE id=%s", (batch_id,)).fetchone()
    empty = {
        "rows": 0,
        "distinct_identities": 0,
        "repeat_rows": 0,
        "identity_fallback_rows": 0,
        "collisions": 0,
        "locality_divergence": 0,
    }
    if batch is None or not batch[0].startswith("listings_"):
        return empty
    if conn.execute(
        "SELECT 1 FROM stage.listing_row WHERE batch_id=%s LIMIT 1", (batch_id,)
    ).fetchone():
        return empty
    kind = "observation" if "_observations_" in batch[0] else "latest"
    out = []
    for row_number, d in conn.execute(
        "SELECT row_number, data FROM raw.row WHERE batch_id=%s ORDER BY row_number", (batch_id,)
    ):
        family = _family(d.get("source_id", ""))
        if family is None:
            raise ValueError(f"unknown listing source {d.get('source_id')!r} in batch {batch_id}")
        lt = "rent" if d.get("listing_type") == "rent" else "sale"
        key, method, flags = identity(family, lt, d)
        price = _num(d.get("price_inr"))
        locality = (d.get("locality") or "").strip()
        if price is None:
            flags.append("no_price")
        if _num(d.get("area_card_sqft")) is None:
            flags.append("no_area")
        if locality and locality.lower() == (d.get("city") or "").strip().lower():
            flags.append("city_level_locality")
        ptype_title = title_ptype(d.get("title"))
        src_type = (d.get("property_type") or "").lower()
        penthouse = (
            "penthouse" in (d.get("title") or "").lower()
        )  # a penthouse is a flat or a house in the sources: not a conflict
        if (
            ptype_title
            and src_type in ("flat", "house", "plot")
            and ptype_title != src_type
            and not (penthouse and src_type != "plot")
        ):
            flags.append("ptype_title_conflict")
        if _CORRIDOR.search(locality):
            flags.append("corridor_like")
        role = "starting" if family == "proptiger" else ("rent" if lt == "rent" else "asking")
        out.append(
            (
                batch_id, row_number, family, kind, key, method, (d.get("listing_id_native") or None), lt, d.get("segment") or "residential",
                "per_month" if lt == "rent" else "total", d.get("property_type"), ptype_title, d.get("city"), locality or None, (d.get("bhk") or title_bhk(d.get("title"))),
                price, _num(d.get("area_card_sqft")), d.get("area_card_basis") or None, _num(d.get("area_slug_sqft")),
                d.get("area_slug_unit") or None, d.get("observed_at") or None, d.get("parser_version"), d.get("adapter_version"),
                (d.get("usable") or "").lower() == "true", (d.get("needs_review") or "").lower() == "true",
                link_quality(family, d.get("raw")), role, flags,
            )
        )  # fmt: skip
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO stage.listing_row(batch_id,row_number,family,file_kind,identity_key,identity_method,native_id,listing_type,segment,"
            "price_unit,ptype_src,ptype_title,city,locality_text,bhk,price_inr,area_card_sqft,area_card_basis,area_slug_sqft,area_slug_unit,observed_at,"
            "parser_version,adapter_version,source_usable,source_needs_review,link_quality,price_role,stage_flags) VALUES "
            "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            out,
        )
    distinct = len({r[4] for r in out})
    fallback = sum(1 for r in out if r[5] == "content_hash")
    collisions, locality_divergence = conn.execute(
        "SELECT count(*) FILTER (WHERE cities > 1 OR ptypes > 1), count(*) FILTER (WHERE localities > 1) FROM ("
        "SELECT count(DISTINCT coalesce(city,'')) cities, count(DISTINCT coalesce(ptype_src,'')) ptypes, "
        "count(DISTINCT coalesce(locality_text,'')) localities FROM stage.listing_row WHERE batch_id=%s GROUP BY identity_key) t",
        (batch_id,),
    ).fetchone()
    return {
        "rows": len(out),
        "distinct_identities": distinct,
        "repeat_rows": len(out) - distinct,
        "identity_fallback_rows": fallback,
        "collisions": collisions,
        "locality_divergence": locality_divergence,
    }
