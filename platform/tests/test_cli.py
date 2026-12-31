import json

import psycopg
from typer.testing import CliRunner

from atlas_platform.cli import app
from tests.test_guard import COLS, MAPPING, row, write


def test_cli_import_reports_then_commits(migrated, tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", migrated)
    path = write(tmp_path, [row("CLI1")])
    sid = "cli_test_src"
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO source_registry(id, origin_family, measure_type, routes, "
            "allowed_area_levels) VALUES (%s,'cli','asking_price',%s,'{city}')",
            (sid, json.dumps({"mapping": MAPPING})),
        )
    try:
        runner = CliRunner()
        args = [
            "import",
            str(path),
            "--source",
            sid,
            "--as-of",
            "2026-11-24",
            "--date-basis",
            "source_observed",
            "--evidence",
            "cli test fixture",
        ]
        first = runner.invoke(app, args)
        assert first.exit_code == 0 and '"to_insert": 1' in first.output
        with psycopg.connect(migrated) as conn:
            assert conn.execute(
                "SELECT count(*) FROM entity WHERE source_id=%s", (sid,)
            ).fetchone() == (0,)
        second = runner.invoke(app, [*args, "--commit"])
        assert second.exit_code == 0 and "committed" in second.output
        with psycopg.connect(migrated) as conn:
            assert conn.execute(
                "SELECT count(*) FROM entity WHERE source_id=%s", (sid,)
            ).fetchone() == (1,)
        missing = runner.invoke(
            app,
            [
                "import",
                str(path),
                "--source",
                "nope",
                "--as-of",
                "2026-11-24",
                "--date-basis",
                "acquired_only",
            ],
        )
        assert missing.exit_code == 2
        assert COLS  # columns used above
    finally:
        with psycopg.connect(migrated, autocommit=True) as conn:
            conn.execute("DELETE FROM locality_review WHERE source_id=%s", (sid,))
            conn.execute("DELETE FROM entity WHERE source_id=%s", (sid,))
            conn.execute("DELETE FROM import_ledger WHERE source_id=%s", (sid,))
            conn.execute("DELETE FROM source_registry WHERE id=%s", (sid,))
