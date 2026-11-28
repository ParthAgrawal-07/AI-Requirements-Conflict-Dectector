"""Event bus edges (US-03, US-29): a failing listener, a double unsubscribe, clearing, choosing
the bus from settings, and a publish that never raises."""

import logging
import uuid
from collections.abc import Iterator
from types import SimpleNamespace

import pytest

from app.realtime import bus
from app.realtime.events import Event, analysis_progress

pytestmark = pytest.mark.unit


def _event(workspace_id: uuid.UUID) -> Event:
    return analysis_progress(
        workspace_id=workspace_id,
        project_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        status="processing",
        progress_percent=50,
        stage="classification",
    )


def test_a_failing_listener_is_logged_and_the_next_still_receives(
    caplog: pytest.LogCaptureFixture,
) -> None:
    test_bus = bus.InProcessEventBus()
    workspace = uuid.uuid4()
    received: list[Event] = []

    def broken(_event: Event) -> None:
        raise RuntimeError("listener")

    test_bus.subscribe(workspace, broken)
    test_bus.subscribe(workspace, received.append)

    with caplog.at_level(logging.ERROR):
        test_bus.publish(_event(workspace))

    assert len(received) == 1
    assert "Event listener failed for analysis.progress" in caplog.text


def test_unsubscribing_twice_is_harmless() -> None:
    test_bus = bus.InProcessEventBus()
    workspace = uuid.uuid4()
    received: list[Event] = []
    unsubscribe = test_bus.subscribe(workspace, received.append)

    unsubscribe()
    unsubscribe()
    test_bus.publish(_event(workspace))

    assert received == []


def test_clear_forgets_published_events() -> None:
    test_bus = bus.InProcessEventBus()
    test_bus.publish(_event(uuid.uuid4()))

    test_bus.clear()

    assert test_bus.published == []


@pytest.fixture
def fresh_bus_cache() -> Iterator[None]:
    bus.get_bus.cache_clear()
    yield None
    bus.get_bus.cache_clear()


def test_memory_setting_uses_the_process_bus(
    monkeypatch: pytest.MonkeyPatch, fresh_bus_cache: None
) -> None:
    monkeypatch.setattr(bus, "get_settings", lambda: SimpleNamespace(realtime_bus="memory"))

    assert bus.get_bus() is bus.memory_bus()
    assert isinstance(bus.memory_bus(), bus.InProcessEventBus)


def test_otherwise_a_redis_bus_is_built_from_the_url(
    monkeypatch: pytest.MonkeyPatch, fresh_bus_cache: None
) -> None:
    built: list[tuple[str, dict[str, object]]] = []
    client = object()

    def from_url(url: str, **kwargs: object) -> object:
        built.append((url, kwargs))
        return client

    monkeypatch.setattr(
        bus,
        "get_settings",
        lambda: SimpleNamespace(realtime_bus="redis", redis_url="redis://cache:6379/1"),
    )
    monkeypatch.setattr(bus.redis.Redis, "from_url", from_url)

    result = bus.get_bus()

    assert isinstance(result, bus.RedisEventBus) and result._client is client
    assert built == [("redis://cache:6379/1", {"socket_connect_timeout": 2, "socket_timeout": 2})]


def test_publish_never_raises(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    class Broken:
        def publish(self, _event: Event) -> None:
            raise RuntimeError("bus down")

    monkeypatch.setattr(bus, "get_bus", lambda: Broken())

    with caplog.at_level(logging.ERROR):
        bus.publish(_event(uuid.uuid4()))

    assert "Publishing analysis.progress failed" in caplog.text


def test_publish_goes_to_the_current_bus(monkeypatch: pytest.MonkeyPatch) -> None:
    test_bus = bus.InProcessEventBus()
    monkeypatch.setattr(bus, "get_bus", lambda: test_bus)
    event = _event(uuid.uuid4())

    bus.publish(event)

    assert test_bus.published == [event]
