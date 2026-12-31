import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "mb_resume_chains.py"


def _load():
    spec = importlib.util.spec_from_file_location("mb_resume_chains", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_seed_of_a_page_url_drops_only_the_page_suffix():
    m = _load()
    assert (
        m.seed_of("https://www.magicbricks.com/flats-for-rent-in-shela-ahmedabad-pppfr/page-3")
        == "https://www.magicbricks.com/flats-for-rent-in-shela-ahmedabad-pppfr"
    )
    assert (
        m.seed_of("https://www.magicbricks.com/flats-for-rent-in-shela-ahmedabad-pppfr")
        == "https://www.magicbricks.com/flats-for-rent-in-shela-ahmedabad-pppfr"
    )


def test_the_last_page_of_each_flagged_seed_is_picked_and_unflagged_seeds_are_left_alone():
    m = _load()
    base_a, base_b = "https://x/a-pppfr", "https://x/b-pppfr"
    urls = [
        base_a,
        base_a + "/page-2",
        base_a + "/page-10",
        base_a + "/page-9",
        base_b,
        base_b + "/page-2",
    ]
    assert sorted(m.last_pages(urls, {base_a})) == [base_a + "/page-10"]


def test_flagged_seeds_come_from_the_audit_lines_that_carry_the_gap_marker():
    m = _load()
    lines = [
        "magicbricks_rent      flats-for-rent-in-shela-ahmedabad-pppfr                says    803  have     57     7%  <-- gap",
        "magicbricks_rent      flats-for-rent-in-vapi-pppfr                           says     40  have     39    97%",
    ]
    assert m.flagged(lines, "magicbricks_rent") == {"flats-for-rent-in-shela-ahmedabad-pppfr"}
