"""The Redis budget guard (Keval — NFR-28, NFR-38, US-31): a monthly allowance per project,
counted atomically, never overspent, reset by the calendar, fail-open on a Redis blip."""

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast

import pytest
import redis
from sqlalchemy.orm import Session

from app.classification import budget as budget_module
from app.classification.budget import (
    ALLOWANCE_CACHE_SECONDS,
    BudgetExceededError,
    RedisBudget,
    UnlimitedBudget,
    _ProjectAllowance,
    get_budget_guard,
)
from app.classification.llm_client import (
    FakeTransport,
    FallbackTransport,
    LLMClient,
    LLMUnavailableError,
)
from app.core import database
from app.core.config import get_settings
from app.models import Project


@pytest.fixture
def client() -> redis.Redis:
    url = get_settings().redis_url
    connection = redis.Redis.from_url(url, socket_connect_timeout=1)
    try:
        connection.ping()
    except redis.RedisError as exc:
        if os.environ.get("REQUIRE_DB") == "1":
            pytest.fail(f"Redis is not reachable: {exc}")
        pytest.skip(f"Redis is not reachable: {exc}")
    return connection


def guard(client: redis.Redis, allowance: int, month: int = 11) -> RedisBudget:
    return RedisBudget(
        client, lambda _project: allowance, now=lambda: datetime(2026, month, 15, tzinfo=UTC)
    )


def test_calls_are_counted_until_the_allowance_and_never_beyond(client: redis.Redis) -> None:
    project = uuid.uuid4()
    budget = guard(client, allowance=2)

    budget.reserve(project)
    budget.reserve(project)
    with pytest.raises(BudgetExceededError):
        budget.reserve(project)

    assert budget.remaining(project) == 0
    assert int(client.get(budget.key(project)) or 0) == 2  # the refused call was given back
    assert 0 < int(client.ttl(budget.key(project))) <= 40 * 24 * 3600


def test_a_failed_allowance_lookup_spends_nothing(client: redis.Redis) -> None:
    project = uuid.uuid4()

    def broken(_project: uuid.UUID | None) -> int:
        raise RuntimeError("settings unavailable")

    budget = RedisBudget(client, broken, now=lambda: datetime(2026, 11, 15, tzinfo=UTC))
    with pytest.raises(RuntimeError):
        budget.reserve(project)

    assert client.get(budget.key(project)) is None


def test_a_new_month_starts_from_zero(client: redis.Redis) -> None:
    project = uuid.uuid4()
    guard(client, allowance=1, month=11).reserve(project)

    december = guard(client, allowance=1, month=12)

    assert december.remaining(project) == 1
    december.reserve(project)


def test_raising_the_cap_lets_a_waiting_project_continue(client: redis.Redis) -> None:
    project = uuid.uuid4()
    allowance = {"calls": 1}
    budget = RedisBudget(client, lambda _p: allowance["calls"])
    budget.reserve(project)
    with pytest.raises(BudgetExceededError):
        budget.reserve(project)

    allowance["calls"] = 5

    assert budget.remaining(project) == 4
    budget.reserve(project)


def test_projects_have_separate_budgets(client: redis.Redis) -> None:
    budget = guard(client, allowance=1)
    first, second = uuid.uuid4(), uuid.uuid4()

    budget.reserve(first)
    budget.reserve(second)

    with pytest.raises(BudgetExceededError):
        budget.reserve(first)


def test_a_redis_outage_lets_the_call_through() -> None:
    class Down:
        def incr(self, key: str) -> int:
            raise redis.ConnectionError("down")

        def get(self, key: str) -> None:
            raise redis.ConnectionError("down")

    budget = RedisBudget(cast(redis.Redis, Down()), lambda _p: 0)

    budget.reserve(uuid.uuid4())  # no exception
    assert budget.remaining(uuid.uuid4()) is None


def test_the_backend_setting_chooses_the_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    get_budget_guard.cache_clear()
    monkeypatch.setenv("LLM_BUDGET_BACKEND", "unlimited")
    get_settings.cache_clear()
    try:
        assert isinstance(get_budget_guard(), UnlimitedBudget)
    finally:
        monkeypatch.delenv("LLM_BUDGET_BACKEND")
        get_settings.cache_clear()
        get_budget_guard.cache_clear()
    assert isinstance(get_budget_guard(), RedisBudget)
    get_budget_guard.cache_clear()


# ── provenance (ADR-31) ─────────────────────────────────────────────────────────────────────
def test_the_client_names_the_model_that_answered() -> None:
    class Down:
        label = "gemini/gemini-2.5-flash"

        def send(self, system: str, user: str) -> str:
            raise LLMUnavailableError("rate limited")

    backup = FakeTransport(["ok"], label="groq/llama-3.3-70b-versatile")
    client = LLMClient(FallbackTransport(Down(), backup))

    assert client.model == "gemini/gemini-2.5-flash"
    client.complete_text("s", "u")
    assert client.model == "groq/llama-3.3-70b-versatile"


def test_the_allowance_is_the_projects_cap_reread_at_most_once_a_minute(
    db_session: Session, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[int] = []

    @contextmanager
    def scope() -> Iterator[Session]:
        opened.append(1)
        yield db_session

    clock = [1000.0]
    monkeypatch.setattr(database, "session_scope", scope)
    monkeypatch.setattr(budget_module, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    project.llm_budget_monthly_calls = 7
    db_session.commit()
    allowance = _ProjectAllowance()

    assert allowance(None) == get_settings().llm_platform_monthly_calls  # no project: no query
    assert allowance(project.id) == 7
    project.llm_budget_monthly_calls = 9
    db_session.commit()
    clock[0] += ALLOWANCE_CACHE_SECONDS - 1
    assert allowance(project.id) == 7  # cached
    clock[0] += 2
    assert allowance(project.id) == 9  # a minute later the raised cap is read
    assert allowance(uuid.uuid4()) == 0  # a project that no longer exists has nothing
    assert len(opened) == 3
