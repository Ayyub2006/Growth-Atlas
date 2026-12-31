"""A MacPc developer-research delivery cannot arrive and be forgotten: its tables have a recorded disposition (plan 2026-12-12 Task 5)."""

from atlas_platform.intake.coverage import disposition, uncovered


def test_developer_research_tables_are_in_the_ledger_as_planned():
    names = ["developer_web_gujarat", "developer_project_ext_gujarat", "developer_mention_gujarat"]
    assert uncovered(names) == []
    for n in names:
        group, status, where = disposition(n)
        assert status == "read" or status == "planned"
        assert "developer" in group.lower()
        assert "profile" in where.lower()
