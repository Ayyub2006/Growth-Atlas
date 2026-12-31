import json
import logging

from atlas_engine.logs import JsonFormatter, strip_queries


def test_strip_queries_removes_query_strings_from_urls_in_text():
    text = "fetch https://example.com/a?owner=x@y.com&tel=9825012345 failed; also http://h/p?q=1."
    cleaned = strip_queries(text)
    assert "owner" not in cleaned and "tel=" not in cleaned and "q=1" not in cleaned
    assert "https://example.com/a" in cleaned and "http://h/p" in cleaned


def test_json_formatter_emits_structured_redacted_lines():
    record = logging.LogRecord(
        "atlas_engine.runner",
        logging.ERROR,
        __file__,
        1,
        "failed https://e.com/x?secret=1",
        None,
        None,
    )
    record.source = "src"
    line = json.loads(JsonFormatter().format(record))
    assert line["level"] == "ERROR" and line["logger"] == "atlas_engine.runner"
    assert line["source"] == "src" and "secret" not in line["message"]
    assert "ts" in line


def test_json_formatter_redacts_contacts_in_messages():
    record = logging.LogRecord(
        "atlas_engine.x", logging.INFO, __file__, 1, "owner a@b.com called 9825012345", None, None
    )
    line = json.loads(JsonFormatter().format(record))
    assert "a@b.com" not in line["message"] and "9825012345" not in line["message"]


def test_non_string_extras_are_cleaned_after_serialisation():
    record = logging.LogRecord("atlas_engine.x", logging.INFO, __file__, 1, "ok", None, None)
    record.payload = {"owner": "a@b.com", "calls": ["9825012345"], "n": 3}
    line = JsonFormatter().format(record)
    parsed = json.loads(line)
    assert "a@b.com" not in line and "9825012345" not in line and parsed["payload"]["n"] == 3
