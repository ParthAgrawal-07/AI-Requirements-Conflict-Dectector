"""WebSocket gateway edges (US-03, US-29, US-38): the Redis fan-out loop, choosing a fan-out,
event filtering, a broken first frame, refused or failing subscriptions and ignored frames."""

import asyncio
import uuid
from collections.abc import Coroutine
from types import SimpleNamespace
from typing import Any, TypeVar

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core import security
from app.core.errors import AppError
from app.models import User
from app.realtime import bus, gateway
from app.realtime.events import Event, analysis_progress

T = TypeVar("T")
unit = pytest.mark.unit


def _run(coro: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coro)


def _user() -> Any:
    return SimpleNamespace(id=uuid.uuid4(), is_active=True)


def _event(workspace_id: uuid.UUID, project_id: uuid.UUID | None) -> Event:
    return Event(type="analysis.progress", workspace_id=workspace_id, project_id=project_id)


class FakeSocket:
    def __init__(self, frames: list[Any] | None = None, error: Exception | None = None) -> None:
        self.frames = list(frames or [])
        self.error = error
        self.sent: list[dict[str, Any]] = []

    async def receive_json(self) -> Any:
        if self.error is not None:
            raise self.error
        return self.frames.pop(0)

    async def send_json(self, data: dict[str, Any]) -> None:
        self.sent.append(data)


class FakeDb:
    def __init__(self, fail_commit: bool = False) -> None:
        self.fail_commit = fail_commit
        self.commits = 0
        self.rollbacks = 0
        self.expired = 0

    def commit(self) -> None:
        self.commits += 1
        if self.fail_commit:
            raise RuntimeError("connection lost")

    def rollback(self) -> None:
        self.rollbacks += 1

    def expire_all(self) -> None:
        self.expired += 1


# ── fan-out ─────────────────────────────────────────────────────────────────────────────────
@unit
def test_the_redis_fanout_waits_for_a_subscription_and_skips_noise(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = uuid.uuid4()
    good = analysis_progress(
        workspace_id=workspace,
        project_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        status="processing",
        progress_percent=5,
    )

    class PubSub:
        subscribed = False

        def __init__(self) -> None:
            self.messages: list[dict[str, Any] | None] = [
                None,
                {"data": b"not json"},
                {"data": good.model_dump_json()},
            ]

        async def get_message(self, timeout: float) -> dict[str, Any] | None:
            return self.messages.pop(0)

    pubsub = PubSub()
    waits: list[float] = []

    async def no_wait(seconds: float) -> None:
        waits.append(seconds)
        pubsub.subscribed = True

    monkeypatch.setattr(gateway.asyncio, "sleep", no_wait)
    fanout = object.__new__(gateway.RedisFanout)
    fanout._pubsub = pubsub  # type: ignore[assignment]

    received = _run(anext(fanout.events()))

    assert received == good
    assert waits == [0.2] and pubsub.messages == []


@unit
def test_memory_setting_gives_an_in_process_fanout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gateway, "get_settings", lambda: SimpleNamespace(realtime_bus="memory"))

    async def make() -> gateway.Fanout:
        return gateway.make_fanout()

    fanout = _run(make())

    assert isinstance(fanout, gateway.MemoryFanout) and fanout._source is bus.memory_bus()


@unit
def test_otherwise_the_fanout_uses_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    urls: list[str] = []
    monkeypatch.setattr(
        gateway,
        "get_settings",
        lambda: SimpleNamespace(realtime_bus="redis", redis_url="redis://cache:6379/2"),
    )
    monkeypatch.setattr(gateway, "RedisFanout", lambda url: urls.append(url) or "redis-fanout")

    assert gateway.make_fanout() == "redis-fanout"
    assert urls == ["redis://cache:6379/2"]


# ── what a socket wants ─────────────────────────────────────────────────────────────────────
@unit
def test_events_of_an_unwatched_workspace_are_dropped() -> None:
    state = gateway._Session(_user())

    assert state.wants(_event(uuid.uuid4(), uuid.uuid4())) is False


@unit
def test_workspace_wide_events_reach_any_watcher_of_the_workspace() -> None:
    workspace = uuid.uuid4()
    state = gateway._Session(_user())
    state.workspaces.add(workspace)
    state.projects.add(uuid.uuid4())

    assert state.wants(_event(workspace, None)) is True
    assert state.wants(_event(workspace, uuid.uuid4())) is False


@unit
def test_a_channel_event_of_a_public_channel_falls_back_to_the_project() -> None:
    workspace, project = uuid.uuid4(), uuid.uuid4()
    state = gateway._Session(_user())
    state.workspaces.add(workspace)
    state.projects.add(project)
    event = Event(
        type="message.created",
        workspace_id=workspace,
        project_id=project,
        channel_id=uuid.uuid4(),
        data={"private": False},
    )

    assert state.wants(event) is True


# ── sign-in ─────────────────────────────────────────────────────────────────────────────────
@unit
def test_a_failed_commit_releases_the_connection_by_rolling_back() -> None:
    db = FakeDb(fail_commit=True)

    with gateway._released(db):  # type: ignore[arg-type]
        pass

    assert (db.commits, db.rollbacks) == (1, 1)


@unit
@pytest.mark.parametrize("found", [None, SimpleNamespace(id=uuid.uuid4(), is_active=False)])
def test_an_unknown_or_deactivated_user_cannot_sign_in(
    monkeypatch: pytest.MonkeyPatch, found: Any
) -> None:
    db = FakeDb()
    monkeypatch.setattr(gateway, "get_user", lambda _db, _subject: found)

    assert gateway._load_active_user(db, uuid.uuid4()) is None  # type: ignore[arg-type]
    assert db.commits == 1


@unit
@pytest.mark.parametrize(
    "socket",
    [
        FakeSocket(error=ValueError("not json")),
        FakeSocket(error=WebSocketDisconnect()),
        FakeSocket(error=TimeoutError()),
        FakeSocket(frames=[["auth"]]),
        FakeSocket(frames=[{"type": "ping"}]),
    ],
    ids=["invalid-json", "disconnected", "timeout", "not-an-object", "not-auth"],
)
def test_a_bad_first_frame_signs_no_one_in(socket: FakeSocket) -> None:
    assert _run(gateway._authenticate(socket, FakeDb())) is None  # type: ignore[arg-type]


# ── subscribing ─────────────────────────────────────────────────────────────────────────────
@unit
def test_a_subscribe_without_a_scope_is_refused() -> None:
    db = FakeDb()

    with pytest.raises(AppError) as refused:
        gateway._check_subscription(db, _user(), {"type": "subscribe", "project_id": None})  # type: ignore[arg-type]

    assert refused.value.code == "scope_required" and refused.value.status_code == 400
    assert db.expired == 0  # refused before any read


@unit
def test_a_member_without_view_is_forbidden(monkeypatch: pytest.MonkeyPatch) -> None:
    db = FakeDb()
    scope = SimpleNamespace(workspace_id=uuid.uuid4(), project_id=uuid.uuid4())
    monkeypatch.setattr(gateway, "resolve_scope", lambda _db, _params: scope)
    monkeypatch.setattr(
        gateway,
        "build_access_context",
        lambda _db, _user, _scope: SimpleNamespace(can=lambda perm: perm != "view"),
    )

    with pytest.raises(AppError) as refused:
        gateway._check_subscription(db, _user(), {"project_id": str(scope.project_id)})  # type: ignore[arg-type]

    assert refused.value.code == "forbidden" and refused.value.status_code == 403
    assert (db.expired, db.commits) == (1, 1)


class RecordingFanout:
    def __init__(self) -> None:
        self.added: list[uuid.UUID] = []

    async def add(self, workspace_id: uuid.UUID) -> None:
        self.added.append(workspace_id)


@unit
def test_an_unexpected_check_error_is_answered_as_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*_args: Any) -> Any:
        raise ValueError("badly formed hexadecimal UUID string")

    monkeypatch.setattr(gateway, "_check_subscription", broken)
    socket, fanout, state = FakeSocket(), RecordingFanout(), gateway._Session(_user())

    _run(gateway._subscribe(socket, FakeDb(), fanout, state, {"project_id": "x"}))  # type: ignore[arg-type]

    assert socket.sent == [{"type": "error", "code": "not_found"}]
    assert fanout.added == [] and state.workspaces == set()


@unit
def test_a_workspace_joined_after_sign_in_starts_listening(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = uuid.uuid4()
    monkeypatch.setattr(gateway, "_check_subscription", lambda *_a: (workspace, None, None))
    socket, fanout, state = FakeSocket(), RecordingFanout(), gateway._Session(_user())

    _run(gateway._subscribe(socket, FakeDb(), fanout, state, {"workspace_id": str(workspace)}))  # type: ignore[arg-type]

    assert fanout.added == [workspace]
    assert state.listening == state.workspaces == state.whole_workspaces == {workspace}
    assert socket.sent == [
        {
            "type": "subscribed",
            "workspace_id": str(workspace),
            "project_id": None,
            "channel_id": None,
        }
    ]


# ── the live socket ─────────────────────────────────────────────────────────────────────────
def test_non_object_and_unknown_frames_are_ignored(
    client: TestClient,
    event_bus: bus.InProcessEventBus,
    user: User,
) -> None:
    with client.websocket_connect("/ws") as socket:
        socket.send_json({"type": "auth", "token": security.create_access_token(user.id)[0]})
        assert socket.receive_json()["type"] == "ready"
        socket.send_json(["subscribe"])
        socket.send_json({"type": "typing"})
        socket.send_json({"type": "ping"})

        assert socket.receive_json() == {"type": "pong"}  # the two frames got no answer
