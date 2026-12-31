"""Stage a drop: every table lands as TEXT in an isolated `intake_<drop>` schema, exactly as delivered, with a receipt per table.

Staging is the ONLY door into the database: the site and the public API role cannot read it, and nothing here touches a production table.
"""

import hashlib
import json
import re
import shlex
import subprocess
from pathlib import Path


def safe_ident(name: str, limit: int = 63) -> str:
    """A lower-case ASCII Postgres identifier: other characters become underscores, a leading digit gets a prefix, long names keep a hash tail."""
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "col"
    if s[0].isdigit():
        s = "c_" + s
    if len(s) > limit:
        s = s[: limit - 9] + "_" + hashlib.sha1(s.encode()).hexdigest()[:8]
    return s


def column_names(header: list[str]) -> list[str]:
    """Safe, unique column names in delivery order: blanks become col_<n>; a repeat gets the first free suffix _2, _3, ... that no earlier column already uses."""
    taken: set[str] = set()
    out = []
    for i, h in enumerate(header, 1):
        base = safe_ident(h) if h.strip() else f"col_{i}"
        name, n = base, 1
        while name in taken:
            n += 1
            name = safe_ident(f"{base}_{n}")
        taken.add(name)
        out.append(name)
    return out


def staging_table_name(rel_path: str) -> str:
    """A stable staging table name from a table identity (the relative path without extension; a trailing date stays when the drop holds several snapshots)."""
    return safe_ident(re.sub(r"\.csv$", "", rel_path))


_SCHEMA = re.compile(r"^intake_[a-z0-9_]{1,54}$")
_DROP_ID = re.compile(r"^[a-z0-9_]{1,60}$")


def validate_schema(name: str) -> str:
    """Only a canonical `intake_<drop>` identifier may ever be created or dropped: nothing else (published, public, a typo, an injection) passes."""
    if not _SCHEMA.fullmatch(name):
        raise ValueError(f"refusing schema {name!r}: staging schemas must match {_SCHEMA.pattern}")
    return name


def resolve_file(drop_dir: Path, rel: str) -> Path:
    """The exact file for a profiled relative path: no fallback to another file with the same name, and never outside the drop directory."""
    base = drop_dir.resolve()
    path = (base / rel).resolve()
    if base not in path.parents or not path.is_file():
        raise FileNotFoundError(f"{rel} is not a file inside the drop directory")
    return path


def staging_ddl(schema: str, table: str, header: list[str]) -> str:
    cols = ", ".join(f'"{c}" text' for c in column_names(header))
    return f'CREATE TABLE "{schema}"."{table}" ({cols});'


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class DockerPsql:
    """Run SQL in the Atlas database container over ssh (`docker exec psql`): no credential is ever handled or printed here."""

    def __init__(
        self,
        host: str | None = "ucrscraper",
        container: str = "realty-atlas-db-1",
        db: str = "atlas",
        user: str = "atlas",
    ):
        inner = f"docker exec -i {container} psql -U {user} -d {db} -v ON_ERROR_STOP=1 -q"
        # host=None runs docker on THIS machine (rehearsal against the throwaway test database)
        self.host = host
        self.inner = inner.split()

    def _cmd(self, extra: list[str]) -> list[str]:
        argv = [*self.inner, *extra]
        # over ssh the remote shell re-parses the line: every argument is shell-quoted so SQL with parentheses / quotes survives intact
        return (
            ["ssh", "-o", "BatchMode=yes", self.host, " ".join(shlex.quote(a) for a in argv)]
            if self.host
            else argv
        )

    def run(self, sql: str) -> str:
        r = subprocess.run(
            self._cmd(["-At", "-f", "-"]), input=sql, capture_output=True, text=True, check=False
        )
        if r.returncode != 0:
            raise RuntimeError(f"psql failed: {r.stderr.strip()[:500]}")
        return r.stdout

    def copy_csv(self, target: str, path: Path) -> None:
        """Stream a local CSV (header row) into `target` ("schema"."table") with COPY FROM STDIN."""
        with open(path, "rb") as fh:
            r = subprocess.run(
                self._cmd(["-c", f"COPY {target} FROM STDIN WITH (FORMAT csv, HEADER true)"]),
                stdin=fh,
                capture_output=True,
                check=False,
            )
        if r.returncode != 0:
            raise RuntimeError(f"copy failed: {r.stderr.decode()[:500]}")


def lit(value) -> str:
    """A SQL literal for a string / number / None (single quotes doubled): receipts only, built from values we computed or the file system gave us."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def array_lit(items: list[str]) -> str:
    return "ARRAY[" + ", ".join(lit(i) for i in items) + "]::text[]" if items else "'{}'::text[]"


def receipt_sql(
    drop_id: str,
    t: dict,
    staging_table: str,
    sha: str,
    rows_loaded: int | None,
    status: str,
    note: str = "",
) -> str:
    cols = [
        {
            "name": c["name"],
            "type": c["type"],
            "null_pct": round(c["null_pct"], 2),
            "unique": c["unique"],
        }
        for c in t["columns"]
    ]
    import json

    return (
        "INSERT INTO intake.receipt (drop_id, table_name, staging_table, file_sha256, bytes, rows_expected, rows_loaded, classified_as, score, match_basis, pii_columns, pii_cleared, columns, status, note) VALUES ("
        f"{lit(drop_id)}, {lit(t['table'])}, {lit(staging_table)}, {lit(sha)}, {t['bytes']}, {t['rows']}, {lit(rows_loaded)}, {lit(t['classified_as'])}, {lit(t['score'])}, {lit(t.get('basis'))}, "
        f"{array_lit(t['pii_columns'])}, {lit(json.dumps(t.get('pii_cleared', [])))}::jsonb, {lit(json.dumps(cols))}::jsonb, {lit(status)}, {lit(note)}) "
        "ON CONFLICT (drop_id, table_name) DO UPDATE SET staging_table = EXCLUDED.staging_table, file_sha256 = EXCLUDED.file_sha256, bytes = EXCLUDED.bytes, "
        "rows_expected = EXCLUDED.rows_expected, rows_loaded = EXCLUDED.rows_loaded, classified_as = EXCLUDED.classified_as, score = EXCLUDED.score, match_basis = EXCLUDED.match_basis, "
        "pii_columns = EXCLUDED.pii_columns, pii_cleared = EXCLUDED.pii_cleared, columns = EXCLUDED.columns, status = EXCLUDED.status, note = EXCLUDED.note, loaded_at = now();"
    )


def stage_drop(
    db,
    drop_dir: Path,
    profiles: list[dict],
    drop_id: str,
    schema: str,
    source: str,
    label: str,
    replace: bool = False,
    skip_pii: bool = False,
    log=print,
) -> dict:
    """Create the staging schema and load every profiled table as TEXT, verifying row counts and writing one receipt per table. Idempotent per drop id.

    Safety: the schema must be a canonical intake_<drop> identifier, is always quoted, and a replace may only drop the schema recorded for THIS drop."""
    validate_schema(schema)
    if not _DROP_ID.fullmatch(drop_id):
        raise ValueError(f"refusing drop id {drop_id!r}")
    names = [staging_table_name(t["table"]) for t in profiles]
    if len(set(names)) != len(names):
        dup = sorted({n for n in names if names.count(n) > 1})
        raise ValueError(
            f"refusing drop {drop_id}: two files would share the same staging table {dup}"
        )
    existing = db.run(
        f"SELECT status, staging_schema FROM intake.drop WHERE id = {lit(drop_id)}"
    ).strip()
    if existing and not replace:
        raise RuntimeError(
            f"drop {drop_id} already exists ({existing}); pass --replace to drop its staging schema and load again"
        )
    if existing:
        recorded = existing.split("|", 1)[1] if "|" in existing else ""
        if recorded != schema:
            raise ValueError(
                f"refusing to replace: drop {drop_id} recorded staging schema {recorded!r}, not {schema!r}"
            )
        db.run(
            f'DROP SCHEMA IF EXISTS "{schema}" CASCADE; DELETE FROM intake.receipt WHERE drop_id = {lit(drop_id)}; DELETE FROM intake.drop WHERE id = {lit(drop_id)};'
        )
    db.run(
        f"CREATE SCHEMA \"{schema}\"; INSERT INTO intake.drop (id, source, label, staging_schema, status) VALUES ({lit(drop_id)}, {lit(source)}, {lit(label)}, {lit(schema)}, 'received');"
    )
    ok = bad = skipped = 0
    for t in profiles:
        path = resolve_file(drop_dir, t["file"])
        sha = file_sha256(path)
        name = staging_table_name(
            t["table"]
        )  # the table identity (dated when a drop holds several snapshots of it)
        if t["pii_columns"] and skip_pii:
            db.run(
                receipt_sql(
                    drop_id,
                    t,
                    name,
                    sha,
                    None,
                    "failed",
                    "skipped: private columns flagged " + ",".join(t["pii_columns"]),
                )
            )
            skipped += 1
            continue
        header = [c["name"] for c in t["columns"]]
        try:
            db.run(staging_ddl(schema, name, header))
            db.copy_csv(f'"{schema}"."{name}"', path)
            loaded = int(db.run(f'SELECT count(*) FROM "{schema}"."{name}"').strip())
        except RuntimeError as e:
            db.run(receipt_sql(drop_id, t, name, sha, None, "failed", str(e)[:300]))
            bad += 1
            log(f"FAILED {t['table']}: {str(e)[:120]}")
            continue
        status = "ok" if loaded == t["rows"] else "row_mismatch"
        db.run(
            receipt_sql(
                drop_id,
                t,
                name,
                sha,
                loaded,
                status,
                "" if status == "ok" else f"expected {t['rows']}, loaded {loaded}",
            )
        )
        ok += status == "ok"
        bad += status != "ok"
        log(f"{status:12} {t['table'][:60]:60} {loaded:>8} rows")
    db.run(
        f"UPDATE intake.drop SET status = {lit('staged' if bad == 0 and skipped == 0 else 'received')}, staged_at = now() WHERE id = {lit(drop_id)};"
    )
    return {"ok": ok, "bad": bad, "skipped": skipped}


def relabel_sql(drop_id: str, t: dict) -> str:
    """Refresh one receipt's classification / privacy labels from a fresh profile (keyed by the stable staging table). Returns a statement that yields the number of rows updated."""
    return (
        "WITH u AS (UPDATE intake.receipt SET "
        f"table_name = {lit(t['table'])}, classified_as = {lit(t['classified_as'])}, score = {lit(t['score'])}, match_basis = {lit(t.get('basis'))}, "
        f"pii_columns = {array_lit(t['pii_columns'])}, pii_cleared = {lit(json.dumps(t.get('pii_cleared', [])))}::jsonb "
        f"WHERE drop_id = {lit(drop_id)} AND staging_table = {lit(staging_table_name(t['table']))} RETURNING 1) SELECT count(*) FROM u;"
    )


def relabel_drop(db, drop_dir: Path, profiles: list[dict], drop_id: str) -> int:
    """Relabel staged receipts from a fresh profile WITHOUT reloading data, but only when the file in hand is the file that was staged:
    the sha256 AND the row count must equal the receipt's (else a changed source could make old staged bytes look newly cleared).
    All receipts are verified before any is updated; each update must touch exactly one receipt."""
    checks = []
    for t in profiles:
        sha = file_sha256(resolve_file(drop_dir, t["file"]))
        got = db.run(
            f"SELECT file_sha256, rows_expected FROM intake.receipt WHERE drop_id = {lit(drop_id)} AND staging_table = {lit(staging_table_name(t['table']))}"
        ).strip()
        rec_sha, _, rec_rows = got.partition("|")
        if not got:
            raise ValueError(f"no staged receipt for {t['table']} in drop {drop_id}")
        if rec_sha != sha:
            raise ValueError(
                f"refusing to relabel {t['table']}: file sha256 {sha[:12]} differs from the staged receipt {rec_sha[:12]}"
            )
        if str(rec_rows) != str(t["rows"]):
            raise ValueError(
                f"refusing to relabel {t['table']}: {t['rows']} rows in the file, {rec_rows} rows staged"
            )
        checks.append(t)
    for t in checks:
        n = db.run(relabel_sql(drop_id, t)).strip()
        if n != "1":
            raise RuntimeError(
                f"relabel of {t['table']} must update exactly one receipt, updated {n or 0}"
            )
    return len(checks)
