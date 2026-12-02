"""Slow-query logging (Role 5): the statement that made a request slow, never its values."""

import logging

import pytest
from sqlalchemy import create_engine, text

from app.core.database import watch_slow_queries


def test_a_slow_query_is_logged_without_its_bound_values(caplog: pytest.LogCaptureFixture) -> None:
    engine = create_engine("sqlite://")
    watch_slow_queries(engine, threshold_ms=0)  # every query counts as slow here

    with caplog.at_level(logging.WARNING, logger="app.db.slow"), engine.connect() as conn:
        conn.execute(text("SELECT :email AS who").bindparams(email="victim@example.com"))

    (record,) = caplog.records
    assert record.getMessage().startswith("Slow query (")
    assert "SELECT ? AS who" in record.getMessage()
    assert "victim@example.com" not in caplog.text


def test_fast_queries_are_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    engine = create_engine("sqlite://")
    watch_slow_queries(engine, threshold_ms=60_000)

    with caplog.at_level(logging.WARNING, logger="app.db.slow"), engine.connect() as conn:
        conn.execute(text("SELECT 1"))

    assert caplog.records == []
