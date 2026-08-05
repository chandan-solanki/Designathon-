"""Structured (JSON) logging setup (roadmap Sprint 14 §3).

Every log line becomes one JSON object on stdout — timestamp, level,
logger name, message, plus whatever request/domain context the call site
attached via `logger.info(..., extra={...})` (request_id, user_id,
session_id, endpoint, latency_ms, status_code, provider — see
app/core/middleware.py and the per-provider logging in
app/providers/local/*). One line per event keeps this greppable/parseable
by a log aggregator later (Sprint 17's Application Insights) without
depending on one now.

configure_logging() must run exactly once, as early as possible in process
startup (see app/main.py) — before build_container() or anything else
logs, so no line is emitted in Python's default unstructured format.
"""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

# Every attribute a plain LogRecord already carries — anything else found on
# a record was passed via `extra={...}` at the call site and is real
# request/domain context, so it gets folded into the JSON body verbatim.
_STANDARD_RECORD_ATTRS = frozenset(
    logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys()
) | {"message", "asctime", "taskName"}


class JsonFormatter(logging.Formatter):
    """Renders one LogRecord as one JSON line. `exc_info`, when present, is
    nested under its own "exception" key rather than appended as a
    multi-line traceback, so every stdout line stays valid, single-line
    JSON."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _STANDARD_RECORD_ATTRS and value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(*, level: int = logging.INFO) -> None:
    """Adds a stdout JSON handler to the root logger, and routes uvicorn's
    own loggers through it too — so uvicorn's startup banner, access log,
    and error log share the same shape as every app-emitted line instead
    of uvicorn's default colored text formatter.

    Deliberately does *not* clear any handlers already on the root logger
    (only on uvicorn's own loggers, which are separate) — pytest's own log
    capture (the `caplog` fixture) attaches its handler to the root logger
    too, and this app's test suite imports app.main (which calls this
    function at module import time) under pytest for every test run.
    Clearing root's handlers here would silently break `caplog` in any
    test that imports the app.
    """
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(level)

    for uvicorn_logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(uvicorn_logger_name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
