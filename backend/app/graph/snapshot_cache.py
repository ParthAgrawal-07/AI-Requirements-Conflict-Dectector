
"""The map snapshot, built once per revision (Dhavni — US-14, NFR-02, NFR-33; CP2 report §2).

At 500 nodes and 2,250 edges one ``GET /projects/{p}/graph`` costs ~50 ms of database work and
Python objects plus ~640 KiB of JSON. Every open map asks for the same thing — the CP2 load test
found 50 viewers opening the map at once waited up to 16 s — so the serialised, gzip-compressed
snapshot is kept in Redis under its ``graph_revision``.

Why a revision is a safe cache key: every map-visible write commits first and then bumps
``projects.graph_revision`` (``app.graph.deltas.publish``). The revision is read *before* the
snapshot, so a snapshot stored under revision ``r`` holds at least change ``r`` — at worst a change
whose bump is still on its way, which the client's next delta re-applies. The existing
``?revision=`` 304 answer relies on the same invariant.

One request normally builds a given revision under a short Redis lock; other requests wait for
that build. If the builder takes longer than the wait limit, another viewer builds independently
rather than waiting indefinitely. Redis being down only costs the speed-up: the snapshot is
then built per request as before.
"""

import gzip
import logging
import time
import uuid
from collections.abc import Callable
from functools import lru_cache
from typing import Protocol

import redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)

TTL_SECONDS = 15 * 60
BUILD_LOCK_SECONDS = 30
WAIT_FOR_BUILDER_SECONDS = 5.0
POLL_SECONDS = 0.05
GZIP_LEVEL = 6

_RELEASE_LOCK_SCRIPT = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
end
return 0
"""


class SnapshotStore(Protocol):
    def get(self, name: str) -> bytes | None: ...

    def set(self, name: str, value: bytes, *, ex: int, nx: bool = False) -> bool: ...

    def release_lock(self, name: str, token: bytes) -> None: ...


class RedisSnapshotStore:
    def __init__(self, client: redis.Redis) -> None:
        self._client = client

    def get(self, name: str) -> bytes | None:
        value = self._client.get(name)
        return value if isinstance(value, bytes) else None

    def set(self, name: str, value: bytes, *, ex: int, nx: bool = False) -> bool:
        return bool(self._client.set(name, value, ex=ex, nx=nx))

    def release_lock(self, name: str, token: bytes) -> None:
        self._client.eval(_RELEASE_LOCK_SCRIPT, 1, name, token)


def cache_key(project_id: uuid.UUID, revision: int, *, include_dismissed: bool) -> str:
    return f"graph:snapshot:{project_id}:{int(include_dismissed)}:{revision}"


def compress(body: bytes) -> bytes:
    return gzip.compress(body, compresslevel=GZIP_LEVEL, mtime=0)


class SnapshotCache:
    def __init__(
        self,
        store: SnapshotStore,
        *,
        wait_seconds: float = WAIT_FOR_BUILDER_SECONDS,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._store = store
        self._wait_seconds = wait_seconds
        self._sleep = sleep
        self._warned_at: float | None = None

    def get_or_build(self, key: str, build: Callable[[], bytes]) -> bytes:
        """Return a gzip-compressed snapshot, building it when necessary."""

        # Keep track of a completed build so a Redis error during cache storage or
        # lock release does not cause the database snapshot to be built a second time.
        built_body: bytes | None = None

        def build_once() -> bytes:
            nonlocal built_body
            if built_body is None:
                built_body = build()
            return built_body

        try:
            return self._get_or_build(key, build_once)
        except redis.RedisError:
            self._warn()
            return compress(build_once())

    def _get_or_build(self, key: str, build: Callable[[], bytes]) -> bytes:
        cached = self._store.get(key)
        if cached is not None:
            return cached

        lock = f"{key}:building"
        token = uuid.uuid4().hex.encode("ascii")

        if self._store.set(lock, token, ex=BUILD_LOCK_SECONDS, nx=True):
            try:
                body = compress(build())
                self._store.set(key, body, ex=TTL_SECONDS)
                return body
            finally:
                # Release only the lock created by this builder. The token check
                # is atomic in Redis, so an expired/replaced lock is left untouched.
                self._store.release_lock(lock, token)

        waited = 0.0
        while waited < self._wait_seconds:
            self._sleep(POLL_SECONDS)
            waited += POLL_SECONDS

            cached = self._store.get(key)
            if cached is not None:
                return cached

        # The builder is slow or gone: answer this viewer rather than wait indefinitely.
        return compress(build())

    def _warn(self) -> None:
        now = time.monotonic()
        if self._warned_at is None or now - self._warned_at > 60:
            self._warned_at = now
            logger.warning("Redis unavailable: map snapshots are built per request")


@lru_cache
def get_snapshot_cache() -> SnapshotCache:
    """FastAPI dependency (tests override it with an in-memory store)."""
    client = redis.Redis.from_url(
        get_settings().redis_url,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    return SnapshotCache(RedisSnapshotStore(client))
