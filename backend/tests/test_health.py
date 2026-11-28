"""Liveness/readiness probes."""

import pytest
from fastapi.testclient import TestClient


def test_liveness_needs_no_dependencies(plain_client: TestClient) -> None:
    response = plain_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_reports_ok_when_dependencies_are_up(client: TestClient) -> None:
    response = client.get("/health/ready")
    body = response.json()
    if body["checks"]["redis"] != "ok":
        pytest.skip("Redis not available in this environment")
    assert response.status_code == 200
    assert body == {"status": "ready", "checks": {"database": "ok", "redis": "ok"}}


@pytest.mark.parametrize(("db_ok", "redis_ok"), [(False, True), (True, False), (False, False)])
def test_readiness_returns_503_when_a_dependency_is_down(
    plain_client: TestClient, monkeypatch: pytest.MonkeyPatch, db_ok: bool, redis_ok: bool
) -> None:
    monkeypatch.setattr("app.api.health._check_database", lambda: db_ok)
    monkeypatch.setattr("app.api.health._check_redis", lambda: redis_ok)

    response = plain_client.get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["database"] == ("ok" if db_ok else "error")
    assert body["checks"]["redis"] == ("ok" if redis_ok else "error")


class _BrokenEngine:
    def connect(self) -> object:
        raise ConnectionError("database down")


class _FakeRedis:
    def __init__(self, ping: object) -> None:
        self._ping = ping
        self.closed = False

    def ping(self) -> object:
        if isinstance(self._ping, Exception):
            raise self._ping
        return self._ping

    def close(self) -> None:
        self.closed = True


@pytest.mark.unit
def test_database_check_reports_false_when_the_engine_cannot_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api import health

    monkeypatch.setattr(health, "get_engine", lambda: _BrokenEngine())
    assert health._check_database() is False


@pytest.mark.unit
@pytest.mark.parametrize(("ping", "expected"), [(True, True), (ConnectionError("down"), False)])
def test_redis_check_reports_the_ping_and_always_closes_the_client(
    monkeypatch: pytest.MonkeyPatch, ping: object, expected: bool
) -> None:
    from app.api import health

    fake = _FakeRedis(ping)
    monkeypatch.setattr(health.redis.Redis, "from_url", lambda *a, **k: fake)
    assert health._check_redis() is expected
    assert fake.closed is True
