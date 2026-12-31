"""Staging DDL: every delivered header becomes a safe, unique, text column; every table name a safe identifier; the control SQL is deterministic."""

from atlas_platform.intake.stage import column_names, safe_ident, staging_ddl, staging_table_name


def test_safe_ident_is_lowercase_ascii_limited_to_63_and_never_empty():
    assert safe_ident("My Col!") == "my_col"
    assert safe_ident("123abc") == "c_123abc"  # an identifier cannot start with a digit
    assert safe_ident("") == "col"
    long = "x" * 100
    assert len(safe_ident(long)) <= 63 and safe_ident(long) != safe_ident(
        long + "y"
    )  # truncation keeps a hash so two long names stay distinct


def test_column_names_dedupe_and_fill_blanks_in_order():
    assert column_names(["id", "Name", "name", "", "id"]) == [
        "id",
        "name",
        "name_2",
        "col_4",
        "id_2",
    ]


def test_staging_table_name_is_stable_and_keeps_the_family_prefix_readable():
    a = staging_table_name("reference/nhb/Housing Loans (State)")
    assert a == staging_table_name("reference/nhb/Housing Loans (State)") and a.startswith(
        "reference_nhb_housing_loans"
    )
    assert len(a) <= 63


def test_staging_ddl_is_text_only_and_quoted():
    ddl = staging_ddl("intake_v6", "gujrera_projects", ["prj_reg_id", "Start Date"])
    assert (
        ddl == 'CREATE TABLE "intake_v6"."gujrera_projects" ("prj_reg_id" text, "start_date" text);'
    )


def test_receipt_sql_is_idempotent_and_escapes_quotes():
    from atlas_platform.intake.stage import lit, receipt_sql

    assert lit("O'Brien") == "'O''Brien'" and lit(None) == "NULL" and lit(5) == "5"
    t = {
        "table": "gujrera_projects",
        "bytes": 10,
        "rows": 3,
        "classified_as": "gujrera_projects",
        "score": 1.0,
        "pii_columns": [],
        "columns": [{"name": "a", "type": "text", "null_pct": 0.0, "unique": False}],
    }
    sql = receipt_sql("v6", t, "gujrera_projects", "abc", 3, "ok")
    assert (
        "ON CONFLICT (drop_id, table_name) DO UPDATE" in sql
        and "'{}'::text[]" in sql
        and "'ok'" in sql
    )


def test_ssh_transport_shell_quotes_every_argument_so_sql_with_parentheses_survives():
    from atlas_platform.intake.stage import DockerPsql

    cmd = DockerPsql(host="h", container="c")._cmd(
        ["-c", 'COPY s."t" FROM STDIN WITH (FORMAT csv, HEADER true)']
    )
    assert (
        cmd[:4] == ["ssh", "-o", "BatchMode=yes", "h"] and len(cmd) == 5
    )  # ONE remote command string
    assert "'COPY s.\"t\" FROM STDIN WITH (FORMAT csv, HEADER true)'" in cmd[4]
    local = DockerPsql(host=None, container="c")._cmd(["-c", "x (y)"])
    assert local[-1] == "x (y)" and local[0] == "docker"  # locally the list is passed as is


class FakeDb:
    """Records every SQL statement; answers the drop lookup like the real control table would."""

    def __init__(self, existing: str = ""):
        self.sql: list[str] = []
        self.existing = existing  # "status|staging_schema" of an existing drop, or ""

    def run(self, sql: str) -> str:
        self.sql.append(sql)
        if sql.startswith("SELECT status, staging_schema FROM intake.drop"):
            return self.existing
        if sql.startswith("SELECT count(*)"):
            return "1"
        return ""

    def copy_csv(self, target, path):
        self.sql.append(f"COPY {target}")


def _profile(name="t", rows=1):
    return {
        "table": name,
        "file": f"{name}.csv",
        "bytes": 1,
        "rows": rows,
        "columns": [{"name": "a", "type": "text", "null_pct": 0.0, "unique": True}],
        "pii_columns": [],
        "classified_as": None,
        "score": 0.0,
    }


def test_stage_rejects_any_schema_outside_the_canonical_intake_namespace_and_never_executes_a_drop(
    tmp_path,
):
    from atlas_platform.intake.stage import stage_drop

    (tmp_path / "t.csv").write_text("a\n1\n")
    for bad in (
        "published",
        "public",
        "intake",
        "intake_x; DROP SCHEMA published",
        "Intake_X",
        "intake_",
        'intake_x"y',
        "intake_" + "a" * 60,
    ):
        db = FakeDb(
            existing="staged|" + bad
        )  # even an existing drop that "recorded" the bad name is refused
        try:
            stage_drop(
                db,
                tmp_path,
                [_profile()],
                "d1",
                bad,
                "macpc",
                "x",
                replace=True,
                log=lambda *_: None,
            )
        except ValueError:
            pass
        else:
            raise AssertionError(f"schema {bad!r} was accepted")
        assert not any("DROP" in s.upper() or "CREATE SCHEMA" in s.upper() for s in db.sql), (
            bad,
            db.sql,
        )


def test_replace_only_drops_the_schema_recorded_for_that_drop_and_quotes_identifiers(tmp_path):
    from atlas_platform.intake.stage import stage_drop

    (tmp_path / "t.csv").write_text("a\n1\n")
    other = FakeDb(
        existing="staged|intake_other"
    )  # drop d1 was staged into intake_other: a different --schema must not be dropped
    try:
        stage_drop(
            other,
            tmp_path,
            [_profile()],
            "d1",
            "intake_mine",
            "macpc",
            "x",
            replace=True,
            log=lambda *_: None,
        )
    except ValueError as e:
        assert "recorded" in str(e)
    else:
        raise AssertionError("replace with a different schema must fail")
    assert not any("DROP SCHEMA" in s.upper() for s in other.sql)
    same = FakeDb(existing="staged|intake_mine")
    stage_drop(
        same,
        tmp_path,
        [_profile()],
        "d1",
        "intake_mine",
        "macpc",
        "x",
        replace=True,
        log=lambda *_: None,
    )
    joined = " ".join(same.sql)
    assert (
        'DROP SCHEMA IF EXISTS "intake_mine" CASCADE' in joined
        and 'CREATE SCHEMA "intake_mine"' in joined
    )


def test_two_files_with_the_same_basename_load_their_own_content(tmp_path):
    from atlas_platform.intake.stage import resolve_file, staging_table_name

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "x.csv").write_text("v\n1\n")
    (tmp_path / "b" / "x.csv").write_text("v\n2\n")
    assert (
        resolve_file(tmp_path, "a/x.csv").read_text() == "v\n1\n"
        and resolve_file(tmp_path, "b/x.csv").read_text() == "v\n2\n"
    )
    assert staging_table_name("a/x.csv") != staging_table_name("b/x.csv")
    try:
        resolve_file(tmp_path, "c/x.csv")
    except FileNotFoundError:
        pass
    else:
        raise AssertionError(
            "a path that does not exist must not fall back to another file with the same name"
        )


def test_receipt_sql_survives_a_header_that_contains_the_old_dollar_quote_tag():
    from atlas_platform.intake.stage import receipt_sql

    t = {
        "table": "t",
        "bytes": 1,
        "rows": 1,
        "classified_as": None,
        "score": 0.0,
        "pii_columns": [],
        "columns": [
            {"name": "x$j$y'; DROP TABLE a;--", "type": "text", "null_pct": 0.0, "unique": False}
        ],
    }
    sql = receipt_sql("d1", t, "t", "abc", 1, "ok")
    assert (
        ", $j$" not in sql and "$j$::jsonb" not in sql
    )  # no dollar-quoted block exists to be closed early (the tag may appear only as DATA inside the quoted literal)
    assert (
        "::jsonb" in sql and "x$j$y''; DROP TABLE a;--" in sql
    )  # the hostile header is one doubled-quote string literal inside the jsonb text


def test_a_drop_is_staged_only_when_nothing_failed_or_was_skipped(tmp_path):
    from atlas_platform.intake.stage import stage_drop

    (tmp_path / "t.csv").write_text("a\n1\n")
    p = _profile()
    p["pii_columns"] = ["note"]
    db = FakeDb()
    res = stage_drop(
        db, tmp_path, [p], "d1", "intake_d1", "macpc", "x", skip_pii=True, log=lambda *_: None
    )
    assert res["skipped"] == 1 and res["bad"] == 0
    last = [s for s in db.sql if s.startswith("UPDATE intake.drop")][-1]
    assert (
        "'received'" in last and "'staged'" not in last
    )  # incomplete: a skipped table means the drop is NOT staged
    full = FakeDb()
    stage_drop(full, tmp_path, [_profile()], "d2", "intake_d2", "macpc", "x", log=lambda *_: None)
    assert "'staged'" in [s for s in full.sql if s.startswith("UPDATE intake.drop")][-1]


def test_column_names_never_emit_the_same_identifier_twice_even_across_suffix_collisions():
    assert column_names(["a", "a", "a_2"]) == [
        "a",
        "a_2",
        "a_2_2",
    ]  # the explicit header a_2 collides with the generated suffix
    assert column_names(["a_2", "a", "a"]) == [
        "a_2",
        "a",
        "a_3",
    ]  # the generated suffix skips an identifier already taken
    names = column_names(["x", "X", "x ", "x_2", "x_2", "", "col_6"])
    assert len(set(names)) == len(names)


def test_staging_refuses_two_files_that_would_share_a_staging_table(tmp_path):
    from atlas_platform.intake.stage import stage_drop

    (tmp_path / "t.csv").write_text("a\n1\n")
    p1, p2 = _profile("a b"), _profile("a_b")  # different tables whose safe names collide
    for p in (p1, p2):
        p["file"] = "t.csv"
    db = FakeDb()
    try:
        stage_drop(db, tmp_path, [p1, p2], "d1", "intake_d1", "macpc", "x", log=lambda *_: None)
    except ValueError as e:
        assert "same staging table" in str(e)
    else:
        raise AssertionError("colliding staging names must be refused before anything is created")
    assert not any("CREATE SCHEMA" in s.upper() for s in db.sql)


class RelabelDb(FakeDb):
    """Answers the receipt lookup with a given sha / row count and reports one updated row for each UPDATE."""

    def __init__(self, sha: str, rows: int, updated: str = "1"):
        super().__init__()
        self.sha, self.rows, self.updated = sha, rows, updated

    def run(self, sql: str) -> str:
        self.sql.append(sql)
        if sql.startswith("SELECT file_sha256, rows_expected FROM intake.receipt"):
            return f"{self.sha}|{self.rows}"
        if sql.startswith("WITH u AS (UPDATE intake.receipt"):
            return self.updated
        return ""


def test_relabel_requires_the_same_file_bytes_and_row_count_and_exactly_one_receipt(tmp_path):
    from atlas_platform.intake.stage import file_sha256, relabel_drop

    f = tmp_path / "t.csv"
    f.write_text("a\n1\n")
    p = _profile("t", rows=1)
    p["file"] = "t.csv"
    ok = RelabelDb(file_sha256(f), 1)
    assert relabel_drop(ok, tmp_path, [p], "d1") == 1
    assert sum(s.startswith("WITH u AS (UPDATE intake.receipt") for s in ok.sql) == 1
    # a changed source file must not relabel the old staged bytes: fail closed, nothing updated
    changed = RelabelDb("0" * 64, 1)
    try:
        relabel_drop(changed, tmp_path, [p], "d1")
    except ValueError as e:
        assert "sha256" in str(e)
    else:
        raise AssertionError("a changed file must fail closed")
    assert not any("UPDATE" in s for s in changed.sql)
    wrong_rows = RelabelDb(file_sha256(f), 2)
    try:
        relabel_drop(wrong_rows, tmp_path, [p], "d1")
    except ValueError as e:
        assert "rows" in str(e)
    else:
        raise AssertionError("a different row count must fail closed")
    # an UPDATE that did not touch exactly one receipt is an error too
    zero = RelabelDb(file_sha256(f), 1, updated="0")
    try:
        relabel_drop(zero, tmp_path, [p], "d1")
    except RuntimeError as e:
        assert "exactly one" in str(e)
    else:
        raise AssertionError("zero updated receipts must raise")
