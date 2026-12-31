"""Operator report: what is staged, what is published, how fresh it is, how much was usable. Read-only; the dated text is the receipt."""

from datetime import UTC, date, datetime
from pathlib import Path

STALE_DAYS = 14  # a published dataset older than this is flagged (a warning, never a block: approximate data keeps flowing)

_DROPS = (
    "SELECT d.id, d.status, count(r.id), count(*) FILTER (WHERE r.status = 'ok'), COALESCE(sum(r.rows_loaded), 0), "
    "count(*) FILTER (WHERE r.match_basis = 'shape'), count(*) FILTER (WHERE r.match_basis = 'family'), "
    "COALESCE(sum(cardinality(r.pii_columns)), 0), COALESCE(max(r.note), '') "
    "FROM intake.drop d LEFT JOIN intake.receipt r ON r.drop_id = d.id GROUP BY d.id, d.received_at ORDER BY d.received_at"
)
_DATASETS = (
    "SELECT c.id, COALESCE(c.as_of::text, ''), c.published_at::date::text, "
    # coverage is a per-dataset metric: only city_listing_summary has a coverage receipt today, every other dataset reports n/a
    "CASE WHEN c.id = 'city_listing_summary' THEN (SELECT COALESCE(sum(rows_total), 0) FROM published.city_listing_coverage)::text ELSE '' END, "
    "CASE WHEN c.id = 'city_listing_summary' THEN (SELECT COALESCE(sum(rows_used), 0) FROM published.city_listing_coverage)::text ELSE '' END "
    "FROM published.dataset_catalog c ORDER BY c.id"
)


def collect(db) -> tuple[list[tuple], list[tuple]]:
    rows = lambda sql: [tuple(x.split("|")) for x in db.run(sql).splitlines() if x]
    return rows(_DROPS), rows(_DATASETS)


def age_days(as_of: str, today: date) -> int | None:
    try:
        return (today - date.fromisoformat(as_of)).days
    except ValueError:
        return None


def format_report(drops: list[tuple], datasets: list[tuple], today: date) -> str:
    out = [f"INTAKE REPORT {today.isoformat()}", "", "Drops (staging):"]
    for d, status, n, ok, rows, shape, fam, pii, note in drops:
        flag = "" if n == ok else "  <-- receipts not all ok"
        out.append(
            f"  {d}: {status}; {ok}/{n} tables ok, {int(rows):,} rows; {shape} shape-validated, {fam} family-routed only; {pii} privacy flags{flag}"
        )
        if note:
            out.append(f"      {note}")
    out += ["", "Published datasets:"]
    if not datasets:
        out.append("  none")
    for ds, as_of, published, delivered, used in datasets:
        age = age_days(as_of, today)
        stale = age is not None and age > STALE_DAYS
        usable = (
            f"{int(used):,} of {int(delivered):,} delivered listings usable ({int(used) / int(delivered) * 100:.1f}%)"
            if delivered != "" and int(delivered)
            else "no coverage receipt for this dataset"
        )
        out.append(
            f"  {ds}: newest capture {as_of or 'unknown'} ({'?' if age is None else f'{age} day' + ('' if age == 1 else 's')} old{'; OLDER SNAPSHOT: follow up for a fresh drop (still published)' if stale else ''}); "
            f"published {published}; {usable}"
        )
    return "\n".join(out) + "\n"


def write_receipt(directory: str | Path, text: str, now: datetime | None = None) -> Path:
    """Save the report as a dated receipt that is never overwritten: UTC timestamp to the second in the name, exclusive create, and a
    -2, -3 suffix if two reports land in the same second."""
    now = now or datetime.now(UTC)
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    stem = f"intake-report-{now.strftime('%Y%m%dT%H%M%SZ')}"
    for n in range(1, 100):
        path = d / (f"{stem}.txt" if n == 1 else f"{stem}-{n}.txt")
        try:
            with open(path, "x", encoding="utf-8") as fh:
                fh.write(text)
            return path
        except FileExistsError:
            continue
    raise RuntimeError(f"could not create a unique receipt name under {d}")
