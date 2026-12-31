"""Data-gap audit: one rule for every place (no state names in the code), the registry cannot drift from the merge or the frontend, the todo names what no block shows."""

import re
from pathlib import Path

from atlas_platform.intake.data_gaps import REGISTRY, Place, audit_place, render_todo, resolve
from atlas_platform.intake.merge_context import SOURCES

PLACES = [Place("state", "Delhi"), Place("city", "Delhi", "Delhi"), Place("state", "Gujarat"), Place("city", "Gujarat", "Ahmedabad"),
          Place("area", "Gujarat", "Ahmedabad", "Bopal"), Place("state", "Maharashtra"), Place("city", "Maharashtra", "Pune"),
          Place("area", "Maharashtra", "Pune", "Baner"), Place("area", "Gujarat", "Surat", "Adajan"), Place("city", "Gujarat", "Surat")]


class Rows:
    def __init__(self, rows): self.rows = rows
    def fetchall(self): return self.rows
    def fetchone(self): return self.rows[0] if self.rows else None


class FakeConn:
    def __init__(self, facts, tables=(), mentions=0): self.facts, self.tables, self.mentions = facts, list(tables), mentions
    def execute(self, sql, params=()):
        if "published.context_fact" in sql: return Rows(self.facts)
        if "information_schema" in sql: return Rows([(t,) for t in self.tables])
        if "count(*)" in sql: return Rows([(self.mentions,)])
        raise AssertionError(sql)


def test_every_source_dataset_is_registered_so_a_new_one_cannot_skip_the_gap_audit():
    assert set(REGISTRY) == set(SOURCES)


def test_every_registered_block_is_a_real_component_and_every_indicator_family_is_read_by_the_frontend():
    web = Path(__file__).resolve().parents[2] / "web"
    ctx = (web / "lib" / "city-context.ts").read_text()
    for ds, (level, block) in REGISTRY.items():
        assert level in ("city", "state")
        if block:
            assert (web / "components" / "atlas" / f"{block}.tsx").exists(), (ds, block)
    assert len(set(re.findall(r'"([a-z_]+_[a-z_]+)"', ctx))) >= 20


def test_resolve_uses_the_same_rule_for_any_state_city_or_area():
    for text, level, name in [("delhi", "city", "Delhi"), ("Ahmedabad", "city", "Ahmedabad"), ("bopal", "area", "Bopal"), ("Baner", "area", "Baner"), ("maharashtra", "state", "Maharashtra")]:
        p = resolve(PLACES, text)
        assert p and p.level == level and name in p.label, text
    assert resolve(PLACES, "zzz nowhere") is None


def test_audit_reports_missing_datasets_for_the_right_level_only():
    g = audit_place(FakeConn([("metro", "city", 3), ("stamp", "state", 1)]), Place("city", "Delhi", "Delhi"))
    assert g.covered == {"metro": 3, "stamp": 1}
    assert "pmay" in g.missing and "metro" not in g.missing
    s = audit_place(FakeConn([("stamp", "state", 1)]), Place("state", "Gujarat"))
    assert "metro" not in s.missing and "nsdp" in s.missing  # a state page owes no city-keyed dataset


def test_audit_lists_unread_staged_tables_that_name_the_place():
    g = audit_place(FakeConn([]), Place("city", "Gujarat", "Surat"), {"reference_x_unmapped": 4})
    assert g.mentions == {"reference_x_unmapped": 4}


def test_todo_lists_unsupported_data_and_places_without_facts_most_searched_first():
    a = audit_place(FakeConn([]), Place("city", "Maharashtra", "Pune"), {"reference_x_unmapped": 2})
    b = audit_place(FakeConn([]), Place("city", "Delhi", "Delhi"), {"reference_x_unmapped": 2})
    t = render_todo([a, b], {"Maharashtra / Pune": 9, "Delhi / Delhi": 3})
    assert "reference_x_unmapped" in t and "names 2 searched place" in t
    assert t.index("Maharashtra / Pune (9") < t.index("Delhi / Delhi (3")


def test_mention_counts_scan_each_table_once_for_all_places():
    class C(FakeConn):
        def __init__(self): super().__init__([]); self.scans = 0
        def execute(self, sql, params=()):
            self.scans += 1
            assert sql.count("FILTER") == 2 and len(params) == 3  # city place = 1 name, area place = 2 names
            return Rows([(5, 0)])
    from atlas_platform.intake.data_gaps import mention_counts
    c = C()
    m = mention_counts(c, [Place("city", "Gujarat", "Surat"), Place("area", "Gujarat", "Ahmedabad", "Bopal")], [("intake_v1", "reference_t")])
    assert c.scans == 1 and m[PLACES[9]] == {"reference_t": 5} and m[Place("area", "Gujarat", "Ahmedabad", "Bopal")] == {}


def test_template_gap_list_matches_the_source():
    from atlas_platform.intake.data_gaps import TEMPLATES_WITHOUT_CONTEXT
    root = Path(__file__).resolve().parents[2]
    for f in TEMPLATES_WITHOUT_CONTEXT:
        assert "CityContextGroup" not in (root / f).read_text(), f  # once the block is added, drop it from the list
    assert "CityContextGroup" in (root / "web/components/atlas/CityLevelReport.tsx").read_text()
