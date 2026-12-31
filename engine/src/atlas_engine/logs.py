"""Structured JSON logs. URLs are logged without query strings; contacts never appear."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from atlas_engine.redact import redact_contacts

URL_WITH_QUERY = re.compile(r"(https?://[^\s?#\"'<>]+)\?[^\s\"'<>]*")
STANDARD_ATTRS = set(logging.LogRecord("", 0, "", 0, "", None, None).__dict__) | {
    "message",
    "asctime",
    "taskName",
}


def strip_queries(text: str) -> str:
    return URL_WITH_QUERY.sub(r"\1", text)


def _clean(text: str) -> str:
    return redact_contacts(strip_queries(text))[0]


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": _clean(record.getMessage()),
        }
        for key, value in record.__dict__.items():
            if key not in STANDARD_ATTRS:
                payload[key] = value
        # Serialise first, then clean the whole line, so nested values cannot slip through.
        return _clean(json.dumps(payload, ensure_ascii=False, default=str))


def configure_logging(logfile: Path | None = None, level: int = logging.INFO) -> None:
    root = logging.getLogger("atlas_engine")
    root.setLevel(level)
    root.handlers.clear()
    formatter = JsonFormatter()
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if logfile:
        logfile.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(RotatingFileHandler(logfile, maxBytes=5_000_000, backupCount=5))
    for handler in handlers:
        handler.setFormatter(formatter)
        root.addHandler(handler)
