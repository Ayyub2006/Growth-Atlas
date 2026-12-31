import json

import pytest

from atlas_engine.formats import jsonlike
from atlas_engine.formats.jsonlike import parse_json


def test_clean_json_uses_the_strict_fast_path():
    result = parse_json('{"price": 85, "city": "Ahmedabad"}')
    assert result.value == {"price": 85, "city": "Ahmedabad"} and result.method == "orjson"
    assert result.notes == () and result.error is None


def test_nan_and_infinity_become_null_without_counting_as_repair():
    result = parse_json('{"a": NaN, "b": Infinity, "c": -Infinity, "d": 1}')
    assert result.value == {"a": None, "b": None, "c": None, "d": 1}
    assert result.method == "stdlib" and "nonfinite_to_null" in result.notes


def test_integers_beyond_64_bit_still_parse():
    result = parse_json('{"id": 1' + "0" * 30 + "}")
    assert result.value == {"id": 10**30} and result.method == "stdlib"
    assert "bigint_exact" in result.notes


def test_comments_and_trailing_commas_are_repaired_and_flagged():
    result = parse_json('{"a": 1, // note\n "b": [1, 2,],}')
    assert result.value == {"a": 1, "b": [1, 2]}
    assert result.method == "repair" and "repaired" in result.notes


def test_truncated_json_is_repaired_and_flagged():
    result = parse_json('{"items": [{"price": "85 Lakh"}, {"price": "52 Lakh"')
    assert result.method == "repair" and result.value["items"][0] == {"price": "85 Lakh"}


def test_single_quotes_and_unquoted_keys_are_repaired():
    result = parse_json("{price: '85 Lakh', city: 'Surat'}")
    assert result.value == {"price": "85 Lakh", "city": "Surat"} and result.method == "repair"


def test_ndjson_keeps_good_lines_and_reports_bad_ones():
    result = parse_json('{"a": 1}\n{"a": 2}\nnot json\n{"a": 3}\n')
    assert result.method == "ndjson" and result.value == [{"a": 1}, {"a": 2}, {"a": 3}]
    assert any("bad_lines=1" in n for n in result.notes)


def test_deep_nesting_is_refused_before_any_parser_runs():
    deep = "[" * 5000 + "]" * 5000
    result = parse_json(deep)
    assert result.value is None and result.error == "depth_exceeded" and result.method == "none"


def test_brackets_inside_strings_do_not_count_as_depth():
    text = json.dumps({"note": "[" * 500})
    assert parse_json(text).value == {"note": "[" * 500}


def test_a_repair_that_invents_values_is_refused(monkeypatch):
    monkeypatch.setattr(jsonlike.json_repair, "loads", lambda text, **kw: {"price": 999999})
    result = parse_json("{price: ")
    assert result.value is None and result.error == "repair_invented"


def test_huge_broken_json_is_not_sent_to_the_repairer():
    broken = '{"a": [' + '"x",' * 100_000
    result = parse_json(broken)
    assert result.value is None and result.error == "too_large_for_repair"


@pytest.mark.parametrize("text", ["", "   ", "not json at all", "<html>", "{", "\x00\x01"])
def test_garbage_never_raises(text):
    result = parse_json(text)
    assert result.value is None or result.method in {"repair", "ndjson", "orjson", "stdlib"}
