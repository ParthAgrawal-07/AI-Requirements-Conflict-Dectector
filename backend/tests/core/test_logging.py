"""Logging setup with request-id correlation (Role 5 — NFR-11 operability).

Pure unit tests: the request-id filter, the JSON formatter and the idempotent root setup.
"""

import json
import logging
import sys
from collections.abc import Iterator
from types import SimpleNamespace

import pytest

from app.core.logging import JsonFormatter, RequestIdFilter, configure_logging, request_id_var

pytestmark = pytest.mark.unit


def _record(msg: str = "hello %s", args: tuple[object, ...] = ("world",)) -> logging.LogRecord:
    return logging.LogRecord("app.test", logging.INFO, __file__, 1, msg, args, None)


@pytest.fixture
def restore_logging() -> Iterator[None]:
    names = ("", "uvicorn", "uvicorn.error", "uvicorn.access")
    saved = [
        (logging.getLogger(n), logging.getLogger(n).handlers[:], logging.getLogger(n).propagate)
        for n in names
    ]
    level = logging.getLogger().level
    yield
    for logger, handlers, propagate in saved:
        logger.handlers = handlers
        logger.propagate = propagate
    logging.getLogger().setLevel(level)


def test_filter_prefers_an_explicit_request_id_then_the_context_then_a_dash() -> None:
    explicit = _record()
    explicit.request_id = "from-extra"
    assert RequestIdFilter().filter(explicit) is True
    assert explicit.request_id == "from-extra"

    token = request_id_var.set("from-context")
    try:
        contextual = _record()
        RequestIdFilter().filter(contextual)
        assert contextual.request_id == "from-context"
    finally:
        request_id_var.reset(token)

    bare = _record()
    RequestIdFilter().filter(bare)
    assert bare.request_id == "-"


def test_json_formatter_writes_one_object_without_and_with_an_exception() -> None:
    record = _record()
    record.request_id = "abc"
    payload = json.loads(JsonFormatter().format(record))
    assert payload["message"] == "hello world"
    assert payload["level"] == "INFO" and payload["logger"] == "app.test"
    assert payload["request_id"] == "abc"
    assert "exception" not in payload

    try:
        raise ValueError("boom")
    except ValueError:
        failed = logging.LogRecord(
            "app.test", logging.ERROR, __file__, 1, "failed", None, sys.exc_info()
        )
    payload = json.loads(JsonFormatter().format(failed))
    assert payload["request_id"] is None
    assert "ValueError: boom" in payload["exception"]


@pytest.mark.parametrize(("json_logs", "formatter"), [(True, JsonFormatter), (False, None)])
def test_configure_logging_installs_one_handler_and_routes_uvicorn(
    restore_logging: None, json_logs: bool, formatter: type[logging.Formatter] | None
) -> None:
    settings = SimpleNamespace(use_json_logs=json_logs, log_level="WARNING")
    for _ in range(2):  # idempotent: a second call replaces, never adds
        configure_logging(settings)  # type: ignore[arg-type]

    root = logging.getLogger()
    assert len(root.handlers) == 1
    handler = root.handlers[0]
    assert any(isinstance(f, RequestIdFilter) for f in handler.filters)
    if formatter is None:
        assert type(handler.formatter) is logging.Formatter
    else:
        assert isinstance(handler.formatter, formatter)
    assert root.level == logging.WARNING
    for name in ("uvicorn", "uvicorn.error"):
        assert logging.getLogger(name).handlers == []
        assert logging.getLogger(name).propagate is True
    access = logging.getLogger("uvicorn.access")
    assert access.handlers == [] and access.propagate is False
