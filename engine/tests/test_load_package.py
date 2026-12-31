"""The generated loaders must never touch the default schema: they create and use their own (override with ATLAS_SCHEMA)."""

import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def _run(script: str, *args: str) -> None:
    subprocess.run([sys.executable, str(SCRIPTS / script), *args], check=True, capture_output=True)


def test_load_all_uses_its_own_schema_and_never_truncates_unqualified(tmp_path):
    (tmp_path / "reference" / "src").mkdir(parents=True)
    (tmp_path / "reference" / "src" / "t_2026-11-27.csv").write_text("a,b\n1,x\n", encoding="utf-8")
    _run("build_load_package.py", str(tmp_path))
    script = (tmp_path / "load_all.sh").read_text(encoding="utf-8")
    assert 'SCHEMA="${ATLAS_SCHEMA:-atlas_handover}"' in script
    assert "CREATE SCHEMA IF NOT EXISTS" in script and "search_path" in script
    assert script.index("search_path") < script.index(
        "TRUNCATE"
    )  # the schema is set before anything is emptied
    subprocess.run(["bash", "-n", str(tmp_path / "load_all.sh")], check=True)  # valid shell
    assert (tmp_path / "TABLES.md").read_text().count("ref__src__t") == 1
