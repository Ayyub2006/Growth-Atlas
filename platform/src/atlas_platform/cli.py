"""atlas-platform command line."""

import json
import os
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Annotated
from uuid import UUID

import typer

from atlas_platform import db, importer, migrate
from atlas_platform import publish as publisher
from atlas_platform.admin.auth import create_admin
from atlas_platform.importer import ImportFailed

app = typer.Typer(no_args_is_help=True, help="Realty Atlas data platform")


def _show(rep) -> None:
    typer.echo(json.dumps(asdict(rep), default=str, indent=2))


@app.command()
def migrate_db() -> None:
    """Apply pending SQL migrations."""
    with db.connect() as conn:
        typer.echo(", ".join(migrate.apply(conn)) or "up to date")


@app.command("ingest-drop")
def ingest_drop(
    drop_dir: Path,
    operator: Annotated[str, typer.Option("--operator")] = "cli",
) -> None:
    """Land a data drop (MANIFEST.json plus CSVs) verbatim in the admin-only raw layer; re-delivery is a no-op."""
    from atlas_platform import ingest

    with db.connect() as conn:
        try:
            rep = ingest.load_drop(conn, drop_dir, operator)
        except ingest.IngestRefused as exc:
            typer.echo(f"REFUSED: {exc}", err=True)
            raise typer.Exit(2) from exc
        conn.commit()
    typer.echo(json.dumps(rep))


@app.command("stage-listings")
def stage_listings() -> None:
    """Stage every landed listing file that is not staged yet (typed rows, source-specific identity); idempotent."""
    from atlas_platform import stage

    out = {}
    with db.connect() as conn:
        for batch_id, name in conn.execute(
            "SELECT id, file_name FROM raw.file_batch WHERE file_name LIKE 'listings\\_%' ORDER BY id"
        ).fetchall():
            out[name] = stage.stage_batch(conn, batch_id)
        conn.commit()
    typer.echo(json.dumps(out, indent=1))


@app.command("build-market")
def build_market() -> None:
    """Rebuild fact listings from staging, then the rent, commercial and sale market cards (idempotent)."""
    from atlas_platform import market

    with db.connect() as conn:
        listings = market.build_listings(conn)
        cards = market.build_cards(conn)
        conn.commit()
    typer.echo(json.dumps({"listings": listings, "cards": cards}))


@app.command("import")
def import_file(
    path: Path,
    source: Annotated[str, typer.Option("--source")],
    as_of: Annotated[str, typer.Option("--as-of", help="YYYY-MM-DD")],
    date_basis: Annotated[
        str,
        typer.Option(
            "--date-basis",
            help="source_observed (the source's collection date is known) or acquired_only (undated)",
        ),
    ],
    evidence: Annotated[
        str, typer.Option("--evidence", help="how the collection date is known")
    ] = "",
    commit: Annotated[bool, typer.Option("--commit", help="commit after the report")] = False,
    operator: Annotated[str, typer.Option("--operator")] = "cli",
) -> None:
    """Stage a file through the duplicate guard; commit only with --commit.

    --as-of is the source's collection date for source_observed, or the day we got the file for
    acquired_only (which never drives an "updated" claim).
    """
    if date_basis not in ("source_observed", "acquired_only"):
        typer.echo("--date-basis must be source_observed or acquired_only", err=True)
        raise typer.Exit(2)
    with db.connect() as conn:
        row = conn.execute("SELECT routes FROM source_registry WHERE id=%s", (source,)).fetchone()
        if row is None or "mapping" not in row[0]:
            typer.echo(f"source {source!r} has no saved mapping (routes.mapping)", err=True)
            raise typer.Exit(2)
        try:
            rep = importer.stage(
                conn,
                path,
                source,
                row[0]["mapping"],
                date.fromisoformat(as_of),
                operator,
                date_basis=date_basis,
                acquired_at=importer.today_ist(),
                evidence_note=evidence,
            )
        except ImportFailed as exc:
            conn.commit()  # keep the failed-attempt ledger row
            typer.echo(f"FAILED: {exc}", err=True)
            raise typer.Exit(1) from exc
        conn.commit()
        _show(rep)
        if rep.blocked_reason:
            raise typer.Exit(3)
        if commit:
            rep = importer.commit(conn, rep.batch_id)
            conn.commit()
            typer.echo("committed")
        else:
            typer.echo(f"staged batch {rep.batch_id}; re-run with --commit or `commit` it")


@app.command("commit")
def commit_batch(batch_id: str) -> None:
    """Commit a staged batch."""
    with db.connect() as conn:
        _show(importer.commit(conn, UUID(batch_id)))
        conn.commit()


@app.command("rollback")
def rollback_batch(batch_id: str) -> None:
    """Roll back a committed batch (erases its contacts first)."""
    with db.connect() as conn:
        importer.rollback(conn, UUID(batch_id))
        conn.commit()
        typer.echo("rolled back")


@app.command("seed")
def seed_reference() -> None:
    """Idempotently seed sources, gazetteer, districts and published stats (after migrate)."""
    from atlas_platform.seed import seed_all

    with db.connect() as conn:
        counts = seed_all(conn, Path("seeds"))
        conn.commit()
        typer.echo(json.dumps(counts))


@app.command("seed-check")
def seed_check() -> None:
    """Exit 1 if reference data is missing (used by deploy/canary.sh)."""
    from atlas_platform.seed import seed_problems

    with db.connect() as conn:
        problems = seed_problems(conn)
    if problems:
        typer.echo("SEED MISSING: " + "; ".join(problems), err=True)
        raise typer.Exit(1)
    typer.echo("seed ok")


@app.command("publish")
def publish_pages() -> None:
    """Recompute locality cards, project placement and the city gate; list changed pages."""
    with db.connect() as conn:
        rep = publisher.publish(conn)
        conn.commit()
        typer.echo(json.dumps({"cards": rep.cards, "changed_pages": rep.changed_pages}))


@app.command("admin-create")
def admin_create(
    name: str,
    env_file: Annotated[Path, typer.Option("--env-file", envvar="ATLAS_ENV_FILE")] = Path(".env"),
) -> None:
    """Create an admin: portal password (prompted), own DB role, TOTP secret.

    Prints the TOTP provisioning URI ONCE. The admin's DB role password goes to the env file as
    ADMIN_DB_PW_<NAME> and is never printed. Needs ADMIN_TOTP_KEY (a Fernet key) in the environment.
    """
    totp_key = os.environ.get("ADMIN_TOTP_KEY")
    if not totp_key:
        typer.echo(
            "ADMIN_TOTP_KEY is not set (python -c 'from cryptography.fernet import Fernet; "
            "print(Fernet.generate_key().decode())')",
            err=True,
        )
        raise typer.Exit(2)
    password = typer.prompt("Portal password", hide_input=True, confirmation_prompt=True)
    with db.connect() as conn:
        try:
            uri = create_admin(conn, name, password, env_file, totp_key)
        except ValueError as exc:
            typer.echo(f"refused: {exc}", err=True)
            raise typer.Exit(2) from exc
        conn.commit()
    typer.echo("Add this to the authenticator app now; it is not shown again:")
    typer.echo(uri)
