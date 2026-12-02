"""Database engine and session management (Role 5).

* ``get_db``        — FastAPI dependency: one session per request.
* ``session_scope`` — context manager for Celery tasks, the CLI and scripts.

Queries slower than ``SLOW_QUERY_MS`` are logged with the request id, so a slow request in the
access log can be traced to the statement that made it slow. Only the SQL text is logged: values
are bound parameters and never appear in it (no requirement text, no e-mail addresses).

Transaction policy: **services commit, the dependency never does.** A request that fails
half-way therefore can't leave partial writes behind.
"""

import logging
import time
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import Connection, ExecutionContext
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger("app.db.slow")

SLOW_QUERY_MS = 500
_STATEMENT_PREVIEW_CHARS = 300


@lru_cache
def get_engine() -> Engine:
    engine = create_engine(
        get_settings().database_url,
        pool_pre_ping=True,  # transparently replace connections dropped by the DB / proxy
        pool_recycle=1800,
    )
    watch_slow_queries(engine)
    return engine


def watch_slow_queries(engine: Engine, threshold_ms: float = SLOW_QUERY_MS) -> None:
    @event.listens_for(engine, "before_cursor_execute")
    def _started(
        conn: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: ExecutionContext | None,
        executemany: bool,
    ) -> None:
        conn.info.setdefault("query_started", []).append(time.perf_counter())

    @event.listens_for(engine, "after_cursor_execute")
    def _finished(
        conn: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: ExecutionContext | None,
        executemany: bool,
    ) -> None:
        started = conn.info.get("query_started")
        if not started:
            return
        elapsed_ms = (time.perf_counter() - started.pop()) * 1000
        if elapsed_ms >= threshold_ms:
            logger.warning(
                "Slow query (%.0f ms): %s",
                elapsed_ms,
                " ".join(statement.split())[:_STATEMENT_PREVIEW_CHARS],
            )


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a request-scoped session."""
    with get_sessionmaker()() as session:
        yield session


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transactional scope for non-request code: commit on success, roll back on error."""
    with get_sessionmaker()() as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
