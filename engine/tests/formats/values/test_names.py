import pytest

from atlas_engine.formats.values.names import parse_name


def test_name_norm_is_lowercase_alphanumerics_only():
    assert parse_name("SUN  Aspire-2 (Phase II)!").norm == "sunaspire2phaseii"
    assert parse_name("સન એસ્પાયર").norm == "સનએસ્પાયર"


def test_spacing_case_and_punctuation_variants_share_a_key():
    a, b = parse_name("SUN ASPIRE"), parse_name(" Sun   Aspire. ")
    assert a.key == b.key == "sun aspire" and a.phase is None


@pytest.mark.parametrize(
    ("text", "key", "phase"),
    [
        ("Sun Aspire Phase 2", "sun aspire", "2"),
        ("Sun Aspire - Phase II", "sun aspire", "2"),
        ("MAHER HOMES - 2", "maher homes", "2"),
        ("Gala Marvella Tower B", "gala marvella", "b"),
        ("Orchid Wing C", "orchid", "c"),
    ],
)
def test_explicit_phase_tokens_are_split_out(text, key, phase):
    result = parse_name(text)
    assert (result.key, result.phase) == (key, phase)


def test_a_bare_trailing_number_stays_in_the_key():
    assert (
        parse_name("Shivesh 621").key == "shivesh 621" and parse_name("Shivesh 621").phase is None
    )
    assert parse_name("Sun Aspire 2").key != parse_name("Sun Aspire").key


def test_only_true_legal_suffixes_are_stripped():
    assert parse_name("Shree Developers Pvt. Ltd.").key == "shree developers"
    assert parse_name("Shree Homes").key == "shree homes"
    assert parse_name("Shree Infra").key != parse_name("Shree Homes").key


@pytest.mark.parametrize("value", ["", None, 0, "!!!", "x" * 5000])
def test_blank_and_hostile_input_never_raise(value):
    result = parse_name(value)
    assert result.raw is not None and (result.ok or result.key == "")


def test_a_name_that_is_only_a_phase_marker_keeps_a_usable_key():
    result = parse_name("Phase 2")
    assert result.key == "phase 2" and result.ok
