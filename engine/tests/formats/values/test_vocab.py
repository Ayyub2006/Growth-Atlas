from atlas_engine.formats.values.vocab import Vocab, map_vocab

PROJECT_TYPE = Vocab.from_mapping(
    {
        "residential": ["Residential/Group Housing", "residential"],
        "mixed": ["Mixed Development"],
        "commercial": ["Commercial"],
        "plotted": ["Plotted Development"],
    }
)


def test_known_value_maps_to_canonical_with_full_confidence():
    result = map_vocab("Residential/Group Housing", PROJECT_TYPE)
    assert (result.canonical, result.confidence, result.ok) == ("residential", 1.0, True)


def test_case_spacing_and_punctuation_variants_map_with_lower_confidence():
    result = map_vocab("  MIXED   development. ", PROJECT_TYPE)
    assert result.canonical == "mixed" and result.ok and result.confidence == 0.9


def test_unmapped_value_keeps_raw_and_is_flagged_not_dropped():
    result = map_vocab("Warehousing Park", PROJECT_TYPE)
    assert result.canonical is None and not result.ok
    assert result.raw == "Warehousing Park" and "unmapped" in result.notes


def test_blank_and_none_are_not_ok_and_never_raise():
    for value in ("", "   ", None, 0):
        result = map_vocab(value, PROJECT_TYPE)
        assert not result.ok and result.canonical is None


def test_duplicate_alias_across_canonicals_is_rejected():
    import pytest

    with pytest.raises(ValueError):
        Vocab.from_mapping({"a": ["x"], "b": ["X"]})
