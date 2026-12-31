"""Stage, commit and roll back an import batch through the section 16e duplicate guard.

Library functions never call conn.commit(); the caller owns the outer transaction.
Nothing reaches entity/observation until commit(). A same-file re-import is blocked at stage
time and (when its as-of is later) re-observes the earlier batch immediately, because a
blocked batch has no commit step.
"""

import csv
import hashlib
import io
import os
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import psycopg
from psycopg.types.json import Jsonb

from atlas_platform import guard, locality
from atlas_platform.guard import GuardReport

PARSER_VERSION = "plan1-0.2"
# Measured 2026-11-25 (tools/bench_import.py, full GujRERA 5.77 MB / 17,129 rows): peak RSS 123 MB,
# about 14.4 MB of RSS per MB of input. Jobs container limit is 768 MB; the cap keeps the peak near 330 MB.
# ponytail: whole-file importer; ceiling = these caps. Upgrade path: Plan 1 Task 9 streaming imports.
MAX_IMPORT_BYTES = 20 * 1024 * 1024
MAX_IMPORT_ROWS = 60_000
_CHUNK = 1024 * 1024


def limits() -> tuple[int, int]:
    """(max bytes, max rows): ATLAS_MAX_IMPORT_BYTES / ATLAS_MAX_IMPORT_ROWS override the defaults."""
    return (
        int(os.environ.get("ATLAS_MAX_IMPORT_BYTES", MAX_IMPORT_BYTES)),
        int(os.environ.get("ATLAS_MAX_IMPORT_ROWS", MAX_IMPORT_ROWS)),
    )


def scan(path: Path) -> tuple[str, int, int]:
    """(sha256, bytes, lines) computed in chunks, so the size check never loads the file."""
    digest, size, lines, last = hashlib.sha256(), 0, 0, b"\n"
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            digest.update(chunk)
            size += len(chunk)
            lines += chunk.count(b"\n")
            last = chunk[-1:]
    return digest.hexdigest(), size, lines + (0 if last == b"\n" else 1)


IST = ZoneInfo("Asia/Kolkata")
DateBasis = Literal["source_observed", "acquired_only"]


def today_ist() -> date:
    """Today's calendar day in India: the day every as-of and acquired date is judged by."""
    return datetime.now(IST).date()


@dataclass(frozen=True)
class Provenance:
    """How the as-of date of a batch is known. There is no default: the caller must say.

    source_observed: the source's own collection date is known (evidence_note says how).
    acquired_only: an undated file; as_of is the day we got it and never drives freshness.
    """

    date_basis: DateBasis
    acquired_at: date | None
    evidence_note: str | None = None


# Index series carry their own period; the batch has no single observation date.
SERIES_PROVENANCE = Provenance("source_observed", None, "index publication period (series_point)")


class ImportFailed(Exception):
    """An import attempt failed; the failure is already in import_ledger."""


def _read(path: Path, mapping: Mapping[str, str]) -> list[dict]:
    reader = csv.DictReader(io.StringIO(path.read_bytes().decode("utf-8-sig"), newline=""))
    missing = sorted({c for c in mapping.values() if c not in (reader.fieldnames or [])})
    if missing:
        raise ImportFailed(f"missing mapped column(s): {', '.join(missing)}")
    return list(reader)


def _check_mapping(mapping: Mapping[str, str]) -> None:
    for ours in mapping:
        if ours.lower().startswith(guard.FORBIDDEN_MAPPING_PREFIXES):
            raise ImportFailed(f"mapping field {ours!r} looks like a contact; contacts go to pii")
    if guard.contact_columns(mapping):  # the SOURCE column is checked too, not just our field name
        raise ImportFailed("contact_column_mapped")


def _ledger(
    conn, batch_id, source_id, sha, as_of, outcome, reason, rep: GuardReport, operator, prov
):
    exists = conn.execute("SELECT 1 FROM source_registry WHERE id=%s", (source_id,)).fetchone()
    conn.execute(
        "INSERT INTO import_ledger(batch_id, source_id, route, file_sha256, as_of, rows_in, "
        "inserted, versioned, skipped, held, quarantined, linked, reobserved, outcome, reason, "
        "operator, parser_version, date_basis, acquired_at, evidence_note) "
        "VALUES (%s,%s,'file',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            batch_id,
            source_id if exists else None,
            sha,
            as_of,
            rep.rows_in,
            rep.to_insert if outcome == "committed" else 0,
            rep.versioned,
            rep.exact_dupes + rep.already_present,
            rep.held,
            rep.quarantined,
            rep.linked,
            rep.reobserved,
            outcome,
            reason,
            operator,
            PARSER_VERSION,
            prov.date_basis,
            prov.acquired_at,
            prov.evidence_note,
        ),
    )


def _fail(conn, batch_id, source_id, sha, as_of, reason, operator, prov) -> ImportFailed:
    future = bool(as_of and prov.acquired_at and as_of > prov.acquired_at)
    if prov.date_basis == "source_observed" and (not prov.evidence_note or future):
        prov = Provenance("acquired_only", prov.acquired_at)  # a rejected attempt claims no date
    _ledger(conn, batch_id, source_id, sha, as_of, "failed", reason, GuardReport(), operator, prov)
    return ImportFailed(reason)


def stage(
    conn: psycopg.Connection,
    path: Path,
    source_id: str,
    mapping: Mapping[str, str],
    as_of: date | None,
    operator: str,
    transform: guard.Transform | None = None,
    *,
    date_basis: DateBasis,
    acquired_at: date,
    evidence_note: str | None = None,
) -> GuardReport:
    """Run the guard over a file and stage the verdicts. Raises ImportFailed (ledgered).

    date_basis and acquired_at are REQUIRED (no default anywhere): 'source_observed' needs the
    source's own collection date as as_of plus an evidence_note; 'acquired_only' means an undated
    file, as_of is the day we got it, and it never drives an "updated" or trend claim.
    """
    if date_basis not in ("source_observed", "acquired_only"):
        raise ValueError(f"date_basis must be source_observed or acquired_only, got {date_basis!r}")
    prov = Provenance(date_basis, acquired_at, (evidence_note or "").strip() or None)
    path = Path(path)
    batch_id = uuid4()
    sha = None
    try:
        with conn.transaction():
            if prov.date_basis == "source_observed":
                if not prov.evidence_note:
                    raise ImportFailed("a source-observed date needs an evidence note")
                if as_of and prov.acquired_at and as_of > prov.acquired_at:
                    raise ImportFailed("future_source_date")  # collected after we received it
            return _stage(
                conn, path, source_id, mapping, as_of, operator, transform, batch_id, prov
            )
    except ImportFailed as exc:
        raise _fail(conn, batch_id, source_id, sha, as_of, str(exc), operator, prov) from exc
    except (OSError, UnicodeDecodeError, psycopg.Error, ValueError, csv.Error) as exc:
        reason = f"{type(exc).__name__}: {exc}"
        raise _fail(conn, batch_id, source_id, sha, as_of, reason, operator, prov) from exc


def _stage(
    conn, path, source_id, mapping, as_of, operator, transform, batch_id, prov
) -> GuardReport:
    source = conn.execute(
        "SELECT enabled FROM source_registry WHERE id=%s", (source_id,)
    ).fetchone()
    if source is None:
        raise ImportFailed(f"unknown source {source_id!r}")
    if not source[0]:
        raise ImportFailed(f"source {source_id!r} is switched off")
    if as_of is None:
        raise ImportFailed("an as-of date is required")
    _check_mapping(mapping)
    sha, size, lines = scan(path)
    max_bytes, max_rows = limits()
    if size > max_bytes or lines > max_rows:
        reason = f"too_large: {size}/{lines}"
        _ledger(
            conn, batch_id, source_id, sha, as_of, "blocked", reason, GuardReport(), operator, prov
        )
        return GuardReport(blocked_reason=reason, batch_id=batch_id)
    file_rows = _read(path, mapping)
    bad_row = guard.contact_in_identifier(file_rows, mapping)
    if bad_row is not None:  # never redact an identifier into a shared key: reject the batch
        raise ImportFailed(f"contact_in_identifier:{bad_row}")
    raw_rows = [guard.redact_row(r, mapping) for r in file_rows]  # no phone/email kept in text

    earlier = conn.execute(
        "SELECT batch_id, as_of, rows_in FROM import_ledger WHERE source_id=%s AND "
        "file_sha256=%s AND outcome='committed' ORDER BY created_at DESC LIMIT 1",
        (source_id, sha),
    ).fetchone()
    if earlier:
        return _blocked_same_file(conn, batch_id, source_id, sha, as_of, operator, earlier, prov)

    norm = transform or guard.normalise_row
    parsed = [norm(raw, mapping) for raw in raw_rows]
    cluster = guard.find_clusters([fields for _, fields in parsed])
    verdicts = _classify(conn, source_id, as_of, parsed, cluster)

    rep = GuardReport(rows_in=len(raw_rows), batch_id=batch_id)
    _count(rep, verdicts)
    _ledger(conn, batch_id, source_id, sha, as_of, "staged", None, rep, operator, prov)
    columns = sorted(set(mapping.values()))
    rows = [
        (
            batch_id,
            n,
            Jsonb({c: raw.get(c) for c in columns}),
            Jsonb(v.payload()),
            v.verdict,
        )
        for n, (raw, v) in enumerate(zip(raw_rows, verdicts, strict=True), start=1)
    ]
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO staging_row(batch_id,row_no,raw,norm,verdict) VALUES (%s,%s,%s,%s,%s)",
            rows,
        )
    return rep


def _blocked_same_file(
    conn, batch_id, source_id, sha, as_of, operator, earlier, prov
) -> GuardReport:
    old_batch, old_as_of, old_rows = earlier
    rep = GuardReport(rows_in=old_rows, blocked_reason="same_file", batch_id=batch_id)
    _ledger(conn, batch_id, source_id, sha, as_of, "blocked", "same_file", rep, operator, prov)
    if old_as_of is None or as_of <= old_as_of:
        return rep
    entities = conn.execute(
        "WITH seen AS (INSERT INTO observation_seen(observation_id, batch_id, seen_on) "
        "SELECT id, %s, %s FROM observation WHERE batch_id=%s RETURNING observation_id) "
        "UPDATE entity SET last_seen = GREATEST(last_seen, %s) WHERE id IN "
        "(SELECT entity_id FROM observation WHERE id IN (SELECT observation_id FROM seen)) "
        "RETURNING id",
        (batch_id, as_of, old_batch, as_of),
    ).fetchall()
    rep.reobserved = len(entities)
    conn.execute(
        "UPDATE import_ledger SET reobserved=%s WHERE batch_id=%s", (len(entities), batch_id)
    )
    return rep


class _Verdict:
    __slots__ = (
        "entity_id",
        "fields",
        "hash",
        "key",
        "link_to",
        "obs_id",
        "reason",
        "reobserve",
        "verdict",
    )

    def __init__(self, verdict, key, fields, **extra):
        self.verdict, self.key, self.fields = verdict, key, fields
        self.hash = guard.fields_hash(fields)
        self.entity_id = extra.get("entity_id")
        self.obs_id = extra.get("obs_id")
        self.link_to = extra.get("link_to")
        self.reason = extra.get("reason")
        self.reobserve = False

    def payload(self) -> dict:
        return {
            "key": self.key,
            "fields": self.fields,
            "hash": self.hash,
            "entity_id": self.entity_id,
            "obs_id": self.obs_id,
            "link_to": self.link_to,
            "reason": self.reason,
            "reobserve": self.reobserve,
        }


def _classify(conn, source_id, as_of, parsed, cluster) -> list[_Verdict]:
    keys = [guard.entity_key(sk, fields) for sk, fields in parsed]
    existing = _existing(conn, source_id, {k for i, k in enumerate(keys) if i not in cluster})
    seen_in_file: dict[str, str] = {}
    out: list[_Verdict] = []
    for index, ((_, fields), key) in enumerate(zip(parsed, keys, strict=True)):
        if index in cluster:
            out.append(_Verdict("quarantined", key, fields, reason="artefact_cluster"))
            continue
        digest = guard.fields_hash(fields)
        if key in seen_in_file:
            same = seen_in_file[key] == digest
            reason = None if same else "in_file_conflict"
            out.append(_Verdict("exact_dupe" if same else "held", key, fields, reason=reason))
            continue
        seen_in_file[key] = digest
        out.append(_against_db(conn, source_id, as_of, key, fields, existing.get(key)))
    return out


def _existing(conn, source_id, keys) -> dict:
    if not keys:
        return {}
    rows = conn.execute(
        "SELECT e.source_key, e.id, e.last_seen, o.id, o.as_of, o.fields_hash, o.fields->>'ptype' "
        "FROM entity e LEFT JOIN observation o ON o.entity_id=e.id "
        "WHERE e.source_id=%s AND e.source_key = ANY(%s)",
        (source_id, list(keys)),
    ).fetchall()
    found: dict = {}
    for key, ent_id, last_seen, obs_id, obs_as_of, obs_hash, ptype in rows:
        entry = found.setdefault(key, {"id": ent_id, "last_seen": last_seen, "obs": []})
        if obs_id is not None:
            entry["obs"].append((obs_id, obs_as_of, obs_hash, ptype))
    return found


def _against_db(conn, source_id, as_of, key, fields, entry) -> _Verdict:
    if entry is None:
        return _new_or_linked(conn, source_id, key, fields)
    digest = guard.fields_hash(fields)
    obs = sorted(entry["obs"], key=lambda o: (o[1], o[0]))
    base = {"entity_id": entry["id"]}
    for obs_id, obs_as_of, obs_hash, _ in obs:
        if obs_as_of == as_of and obs_hash == digest:
            return _present(entry, as_of, key, fields, obs_id, base)
    if any(o[1] == as_of for o in obs):
        return _Verdict("held", key, fields, reason="contradiction", **base)
    prior = [o for o in obs if o[1] <= as_of]
    new_type = fields.get("ptype")
    if prior and prior[-1][3] and new_type and prior[-1][3] != new_type:
        return _Verdict("held", key, fields, reason="type_change", **base)
    if prior and prior[-1][2] == digest:
        return _present(entry, as_of, key, fields, prior[-1][0], base)
    return _Verdict("version", key, fields, **base)


def _present(entry, as_of, key, fields, obs_id, base) -> _Verdict:
    verdict = _Verdict("present", key, fields, obs_id=obs_id, **base)
    verdict.reobserve = entry["last_seen"] is None or as_of > entry["last_seen"]
    return verdict


def _new_or_linked(conn, source_id, key, fields) -> _Verdict:
    link = _find_link(conn, source_id, fields)
    if link is None:
        return _Verdict("new", key, fields)
    return _Verdict("linked", key, fields, link_to=link)


def _find_link(conn, source_id, fields) -> int | None:
    """Same property on another origin family: type, BHK, locality, area and price within 3%."""
    if not (fields.get("price") and fields.get("area") and fields.get("locality_norm")):
        return None
    rows = conn.execute(
        "SELECT e.id, o.fields->>'price', o.fields->>'area' FROM entity e "
        "JOIN source_registry s ON s.id=e.source_id "
        "JOIN LATERAL (SELECT fields FROM observation WHERE entity_id=e.id "
        "  ORDER BY as_of DESC, id DESC LIMIT 1) o ON true "
        "WHERE e.source_id <> %s AND s.origin_family <> "
        "  (SELECT origin_family FROM source_registry WHERE id=%s) "
        "AND o.fields->>'ptype' IS NOT DISTINCT FROM %s "
        "AND o.fields->>'bhk' IS NOT DISTINCT FROM %s "
        "AND o.fields->>'locality_norm' = %s ORDER BY e.id",
        (source_id, source_id, fields.get("ptype"), fields.get("bhk"), fields["locality_norm"]),
    ).fetchall()
    for ent_id, price, area in rows:
        if guard.within_tolerance(price, fields["price"]) and guard.within_tolerance(
            area, fields["area"]
        ):
            return ent_id
    return None


def _count(rep: GuardReport, verdicts: list[_Verdict]) -> None:
    counts = Counter(v.verdict for v in verdicts)
    rep.exact_dupes = counts["exact_dupe"]
    rep.already_present = counts["present"]
    rep.versioned = counts["version"]
    rep.held = counts["held"]
    rep.quarantined = counts["quarantined"]
    rep.linked = counts["linked"]
    rep.to_insert = counts["new"] + counts["linked"]
    rep.reobserved = sum(1 for v in verdicts if v.verdict == "present" and v.reobserve)
    rep.held_reasons = dict(Counter(v.reason for v in verdicts if v.verdict == "held"))


def report_for(conn: psycopg.Connection, batch_id: UUID) -> GuardReport:
    """Rebuild a batch's GuardReport from the ledger and its staged verdicts."""
    led = conn.execute(
        "SELECT rows_in, outcome, reason, reobserved FROM import_ledger WHERE batch_id=%s",
        (batch_id,),
    ).fetchone()
    if led is None:
        raise ImportFailed(f"unknown batch {batch_id}")
    rep = GuardReport(rows_in=led[0], batch_id=batch_id, reobserved=led[3])
    if led[1] == "blocked":
        rep.blocked_reason = led[2]
        return rep
    counts = dict(
        conn.execute(
            "SELECT verdict, count(*) FROM staging_row WHERE batch_id=%s GROUP BY 1", (batch_id,)
        ).fetchall()
    )
    rep.exact_dupes = counts.get("exact_dupe", 0)
    rep.already_present = counts.get("present", 0)
    rep.versioned = counts.get("version", 0)
    rep.held = counts.get("held", 0)
    rep.quarantined = counts.get("quarantined", 0)
    rep.linked = counts.get("linked", 0)
    rep.to_insert = counts.get("new", 0) + counts.get("linked", 0)
    rep.held_reasons = dict(
        conn.execute(
            "SELECT norm->>'reason', count(*) FROM staging_row WHERE batch_id=%s AND "
            "verdict='held' GROUP BY 1",
            (batch_id,),
        ).fetchall()
    )
    return rep


def commit(conn: psycopg.Connection, batch_id: UUID) -> GuardReport:
    """Apply a staged batch in one transaction."""
    led = conn.execute(
        "SELECT source_id, as_of, outcome FROM import_ledger WHERE batch_id=%s FOR UPDATE",
        (batch_id,),
    ).fetchone()
    if led is None or led[2] != "staged":
        state = "unknown" if led is None else led[2]
        raise ImportFailed(f"batch {batch_id} is not staged (state: {state})")
    source_id, as_of, _ = led
    try:
        with conn.transaction():
            _apply(conn, batch_id, source_id, as_of)
            conn.execute(
                "UPDATE import_ledger SET outcome='committed', inserted="
                "(SELECT count(*) FROM staging_row WHERE batch_id=%s AND verdict IN ('new','linked'))"
                " WHERE batch_id=%s",
                (batch_id, batch_id),
            )
    except psycopg.Error as exc:
        conn.execute(
            "UPDATE import_ledger SET outcome='failed', reason=%s WHERE batch_id=%s",
            (f"commit failed: {exc}", batch_id),
        )
        raise ImportFailed(f"commit failed: {exc}") from exc
    return report_for(conn, batch_id)


def _apply(conn, batch_id, source_id, as_of) -> None:
    rows = conn.execute(
        "SELECT verdict, norm FROM staging_row WHERE batch_id=%s AND "
        "verdict IN ('new','linked','version','present') ORDER BY row_no",
        (batch_id,),
    ).fetchall()
    for verdict, norm in rows:
        if verdict in ("new", "linked"):
            entity_id = _insert_entity(conn, batch_id, source_id, as_of, norm)
            _place(conn, entity_id, source_id, norm["fields"])
            _insert_observation(conn, batch_id, entity_id, as_of, norm)
            if verdict == "linked":
                conn.execute(
                    "INSERT INTO entity_link(entity_a, entity_b, batch_id) VALUES (%s,%s,%s) "
                    "ON CONFLICT DO NOTHING",
                    (norm["link_to"], entity_id, batch_id),
                )
        elif verdict == "version":
            _insert_observation(conn, batch_id, norm["entity_id"], as_of, norm)
        else:
            conn.execute(
                "INSERT INTO observation_seen(observation_id, batch_id, seen_on) "
                "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                (norm["obs_id"], batch_id, as_of),
            )
        conn.execute(
            "UPDATE entity SET last_seen = GREATEST(last_seen, %s) WHERE id=%s",
            (as_of, norm["entity_id"] if verdict in ("version", "present") else entity_id),
        )


def _place(conn, entity_id, source_id, fields) -> None:
    """Attach the entity to its locality; an unmatched row stays committed with area_id NULL."""
    city = fields.get("city")
    area_id = None
    if city and fields.get("locality"):
        area_id = locality.match_locality(conn, fields["locality"], city, source_id)
    if area_id is None and city and fields.get("address") and not fields.get("locality"):
        area_id = locality.match_locality_in_address(conn, fields["address"], city, source_id)
    if area_id is not None:
        conn.execute("UPDATE entity SET area_id=%s WHERE id=%s", (area_id, entity_id))


def _insert_entity(conn, batch_id, source_id, as_of, norm) -> int:
    return conn.execute(
        "INSERT INTO entity(source_id, source_key, first_batch, first_seen, last_seen) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING id",
        (source_id, norm["key"], batch_id, as_of, as_of),
    ).fetchone()[0]


def _insert_observation(conn, batch_id, entity_id, as_of, norm) -> None:
    obs_id = conn.execute(
        "INSERT INTO observation(entity_id, batch_id, as_of, fields, fields_hash) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING id",
        (entity_id, batch_id, as_of, Jsonb(norm["fields"]), norm["hash"]),
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO observation_seen(observation_id, batch_id, seen_on) VALUES (%s,%s,%s)",
        (obs_id, batch_id, as_of),
    )


def rollback(conn: psycopg.Connection, batch_id: UUID) -> None:
    """Undo a committed (or re-observing) batch.

    Contacts of entities the batch first created are erased through pii.erase_entity BEFORE the
    entities are deleted (the FK is RESTRICT). Refuses if a later batch depends on those entities.
    """
    led = conn.execute(
        "SELECT outcome FROM import_ledger WHERE batch_id=%s FOR UPDATE", (batch_id,)
    ).fetchone()
    if led is None or led[0] not in ("committed", "blocked"):
        raise ImportFailed(f"batch {batch_id} cannot be rolled back (state: {led and led[0]})")
    with conn.transaction():
        created = [
            r[0] for r in conn.execute("SELECT id FROM entity WHERE first_batch=%s", (batch_id,))
        ]
        if created:
            later = conn.execute(
                "SELECT count(*) FROM observation WHERE entity_id = ANY(%s) AND batch_id <> %s",
                (created, batch_id),
            ).fetchone()[0]
            if later:
                raise ImportFailed(
                    "a later batch added observations to entities this batch created"
                )
        touched = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT o.entity_id FROM observation_seen s "
                "JOIN observation o ON o.id=s.observation_id WHERE s.batch_id=%s",
                (batch_id,),
            )
            if r[0] not in set(created)
        ]
        for entity_id in created:
            conn.execute("SELECT pii.erase_entity(%s, 'rollback')", (entity_id,))
        conn.execute("DELETE FROM entity_link WHERE batch_id=%s", (batch_id,))
        conn.execute("DELETE FROM observation_seen WHERE batch_id=%s", (batch_id,))
        conn.execute("DELETE FROM observation WHERE batch_id=%s", (batch_id,))
        conn.execute("DELETE FROM series_point WHERE batch_id=%s", (batch_id,))
        conn.execute("DELETE FROM entity WHERE first_batch=%s", (batch_id,))
        conn.execute(
            "UPDATE entity e SET last_seen = (SELECT max(s.seen_on) FROM observation_seen s "
            "JOIN observation o ON o.id=s.observation_id WHERE o.entity_id=e.id) "
            "WHERE e.id = ANY(%s)",
            (touched,),
        )
        conn.execute(
            "UPDATE import_ledger SET outcome='rolled_back' WHERE batch_id=%s", (batch_id,)
        )


def price_history(conn: psycopg.Connection, entity_id: int) -> list[Decimal]:
    rows = conn.execute(
        "SELECT fields->>'price' FROM observation WHERE entity_id=%s AND fields->>'price' "
        "IS NOT NULL ORDER BY as_of, id",
        (entity_id,),
    ).fetchall()
    return [Decimal(r[0]) for r in rows]


def supply_count(conn: psycopg.Connection) -> int:
    """Properties counted once: a linked duplicate (entity_b of a link) is not counted."""
    return conn.execute(
        "SELECT count(*) FROM entity e WHERE NOT EXISTS "
        "(SELECT 1 FROM entity_link l WHERE l.entity_b=e.id)"
    ).fetchone()[0]
