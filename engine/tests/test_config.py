from pathlib import Path

import pytest
from pydantic import ValidationError

from atlas_engine.config import ConsentStatus, Settings, SourceConfig, load_sources

BASE = """
id: {id}
tier: {tier}
consent: {consent}
hosts: [example.com]
adapter: sitemap
seeds: ["https://example.com/sitemap.xml"]
"""
DECISION = "decision_file: docs/access_decisions/{id}.md\n"


def write(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / f"{name}.yaml"
    path.write_text(body)
    return path


def test_load_sources_validates_yaml(tmp_path: Path):
    body = BASE.format(id="a", tier="A", consent="approved") + DECISION.format(id="a")
    write(tmp_path, "a", body)
    sources = load_sources(tmp_path)
    assert set(sources) == {"a"}
    assert isinstance(sources["a"], SourceConfig)
    assert sources["a"].consent is ConsentStatus.APPROVED
    assert sources["a"].rate_seconds == 3.0
    assert sources["a"].contacts == "drop"


def test_unknown_consent_value_is_rejected(tmp_path: Path):
    write(tmp_path, "a", BASE.format(id="a", tier="A", consent="maybe"))
    with pytest.raises(ValidationError):
        load_sources(tmp_path)


def test_rate_below_three_seconds_needs_a_decision_file(tmp_path: Path):
    body = BASE.format(id="a", tier="A", consent="pending_consent") + "rate_seconds: 2.0\n"
    write(tmp_path, "a", body)
    with pytest.raises(ValidationError):
        load_sources(tmp_path)
    write(tmp_path, "a", body + DECISION.format(id="a"))
    assert load_sources(tmp_path)["a"].rate_seconds == 2.0


def test_approved_requires_a_decision_file(tmp_path: Path):
    write(tmp_path, "a", BASE.format(id="a", tier="A", consent="approved"))
    with pytest.raises(ValidationError):
        load_sources(tmp_path)


def test_tier_c_cannot_be_approved(tmp_path: Path):
    body = BASE.format(id="c", tier="C", consent="approved") + DECISION.format(id="c")
    write(tmp_path, "c", body)
    with pytest.raises(ValidationError):
        load_sources(tmp_path)


def test_contacts_vault_requires_a_decision_file(tmp_path: Path):
    body = BASE.format(id="a", tier="A", consent="pending_consent") + "contacts: vault\n"
    write(tmp_path, "a", body)
    with pytest.raises(ValidationError):
        load_sources(tmp_path)


def test_render_option_is_not_supported(tmp_path: Path):
    body = BASE.format(id="a", tier="A", consent="pending_consent") + "render: true\n"
    write(tmp_path, "a", body)
    with pytest.raises(ValidationError):
        load_sources(tmp_path)


def test_duplicate_source_ids_are_rejected(tmp_path: Path):
    write(tmp_path, "a1", BASE.format(id="a", tier="A", consent="pending_consent"))
    write(tmp_path, "a2", BASE.format(id="a", tier="A", consent="pending_consent"))
    with pytest.raises(ValueError, match="duplicate"):
        load_sources(tmp_path)


def test_settings_fail_fast_without_contact_email(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@127.0.0.1:5433/x")
    monkeypatch.delenv("ATLAS_CONTACT_EMAIL", raising=False)
    with pytest.raises(ValueError, match="ATLAS_CONTACT_EMAIL"):
        Settings.from_env()


def test_settings_read_optional_runtime_options(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@127.0.0.1:5433/x")
    monkeypatch.setenv("ATLAS_CONTACT_EMAIL", "me@example.com")
    monkeypatch.setenv("ATLAS_DB_SCHEMA", "t_abc")
    monkeypatch.setenv("ATLAS_SOURCES_DIR", str(tmp_path / "src"))
    monkeypatch.setenv("ATLAS_ROOT", str(tmp_path))
    monkeypatch.setenv("ATLAS_MIN_FREE_GB", "12")
    settings = Settings.from_env()
    assert settings.db_schema == "t_abc" and settings.min_free_gb == 12.0
    assert settings.sources_dir == tmp_path / "src" and settings.root == tmp_path
    assert settings.user_agent == "AtlasResearchBot/0.1 (+contact: me@example.com)"


def test_max_depth_defaults_to_three_and_cannot_be_negative(tmp_path: Path):
    write(tmp_path, "a", BASE.format(id="a", tier="A", consent="pending_consent"))
    assert load_sources(tmp_path)["a"].max_depth == 3
    write(
        tmp_path, "a", BASE.format(id="a", tier="A", consent="pending_consent") + "max_depth: -1\n"
    )
    with pytest.raises(ValidationError):
        load_sources(tmp_path)


def test_dependencies_stay_in_line_with_the_rendering_decision():
    """Headless rendering was approved by the owner on 2026-11-26 (docs/DECISIONS.md); stealth and scraping-evasion libraries stay out."""
    text = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text()
    assert "playwright" in text  # the approved renderer
    for banned in (
        "trafilatura",
        "undetected",
        "stealth",
        "cloudscraper",
        "curl_cffi",
        "playwright-stealth",
    ):
        assert banned not in text


def test_every_shipped_source_config_is_valid_and_its_gazetteer_exists():
    root = Path(__file__).resolve().parents[1] / "config"
    for source in load_sources(root / "sources").values():
        if source.gazetteer:
            assert (root / "gazetteer" / f"{source.gazetteer}.yaml").exists(), source.id


def test_a_complete_example_listing_source_ships_as_a_template():
    root = Path(__file__).resolve().parents[1] / "config"
    example = load_sources(root / "sources")["example_listing"]
    assert example.consent is ConsentStatus.EXCLUDED and example.field_map and example.gazetteer
    assert isinstance(example.options["fields"]["price"], list)


def test_measure_type_accepts_only_the_seven_contract_values():
    from envkit import make_source

    from atlas_engine.config import MEASURE_TYPES

    assert set(MEASURE_TYPES) == {
        "asking_price",
        "registered_txn_index",
        "lender_valuation_index",
        "statutory_rate",
        "supply",
        "rent",
        "context",
    }
    assert make_source(measure_type="supply").measure_type == "supply"
    with pytest.raises(ValueError):
        make_source(measure_type="price")


def test_measure_type_is_optional_for_now():
    from envkit import make_source

    assert make_source().measure_type is None


def test_every_shipped_source_that_declares_a_measure_type_declares_a_valid_one():
    from atlas_engine.config import MEASURE_TYPES, load_sources

    sources = load_sources(Path(__file__).resolve().parents[1] / "config" / "sources")
    declared = {s.id: s.measure_type for s in sources.values() if s.measure_type}
    assert declared["gujrera"] == "supply" and set(declared.values()) <= set(MEASURE_TYPES)


def test_url_allow_patterns_scope_a_source_and_no_patterns_means_everything():
    from atlas_engine.config import SourceConfig, url_in_scope

    base = {
        "id": "s",
        "tier": "A",
        "consent": "pending_consent",
        "hosts": ("h.example",),
        "adapter": "sitemap",
    }
    open_src = SourceConfig(**base)
    scoped = SourceConfig(
        **base,
        options={"url_allow": [r"/residential-projects/ahmedabad/[^/]+$", r"/township/shantigram"]},
    )
    assert url_in_scope(open_src, "https://h.example/blogs/x")
    assert url_in_scope(scoped, "https://h.example/residential-projects/ahmedabad/amora")
    assert url_in_scope(scoped, "https://h.example/township/shantigram-ahmedabad")
    assert not url_in_scope(scoped, "https://h.example/residential-projects/mumbai/airica")
    assert not url_in_scope(scoped, "https://h.example/blogs/ahmedabad-living")
    assert not url_in_scope(scoped, "https://h.example/residential-projects/ahmedabad/a/b")


def test_url_deny_patterns_override_allow():
    from atlas_engine.config import SourceConfig, url_in_scope

    src = SourceConfig(
        id="s", tier="A", consent="pending_consent", hosts=("h.example",), adapter="sitemap",
        options={"url_allow": [r"/news/"], "url_deny": [r"(?i)draw|result|waiting|selected"]},
    )  # fmt: skip
    assert url_in_scope(src, "https://h.example/news/dtps-417-notice.pdf")
    assert not url_in_scope(src, "https://h.example/news/sanandawasdrawresult.pdf")
    assert not url_in_scope(src, "https://h.example/other/x.pdf")
    only_deny = SourceConfig(
        id="s",
        tier="A",
        consent="pending_consent",
        hosts=("h.example",),
        adapter="sitemap",
        options={"url_deny": ["secret"]},
    )
    assert url_in_scope(only_deny, "https://h.example/a") and not url_in_scope(
        only_deny, "https://h.example/secret/a"
    )


def test_scope_matching_sees_percent_encoded_paths_after_decoding():
    from atlas_engine.config import SourceConfig, url_in_scope

    src = SourceConfig(
        id="s", tier="A", consent="pending_consent", hosts=("h.example",), adapter="sitemap",
        options={"url_allow": [r"/news/"], "url_deny": [r"(?i)draw|result"]},
    )  # fmt: skip
    assert not url_in_scope(src, "https://h.example/news/sanand%20draw%20list.pdf")
    assert not url_in_scope(src, "https://h.example/news/%64raw.pdf")  # %64 = d
    assert not url_in_scope(src, "https://h.example/news/%2564raw.pdf")  # double-encoded
    assert url_in_scope(src, "https://h.example/news/dtps%20417.pdf")


def test_a_redirect_out_of_scope_is_refused():
    from atlas_engine.config import SourceConfig
    from atlas_engine.fetcher import Fetcher

    src = SourceConfig(
        id="s", tier="A", consent="pending_consent", hosts=("h.example",), adapter="sitemap",
        options={"url_deny": [r"(?i)result"]},
    )  # fmt: skip
    assert (
        Fetcher._redirect_target(src, "https://h.example/a.pdf", "/ok.pdf")
        == "https://h.example/ok.pdf"
    )
    assert Fetcher._redirect_target(src, "https://h.example/a.pdf", "/draw-RESULT.pdf") is None


def test_deny_sees_deeply_encoded_words_and_allow_ignores_the_query_string():
    from atlas_engine.config import SourceConfig, url_in_scope

    src = SourceConfig(
        id="s", tier="A", consent="pending_consent", hosts=("h.example",), adapter="sitemap",
        options={"url_allow": [r"/news/[^/]+\.pdf$"], "url_deny": [r"(?i)draw"]},
    )  # fmt: skip
    assert not url_in_scope(src, "https://h.example/news/%25252564raw.pdf")  # four layers deep
    assert not url_in_scope(
        src, "https://h.example/other/x?next=/news/a.pdf"
    )  # allow must not match inside the query
    assert url_in_scope(src, "https://h.example/news/a.pdf?v=2")
