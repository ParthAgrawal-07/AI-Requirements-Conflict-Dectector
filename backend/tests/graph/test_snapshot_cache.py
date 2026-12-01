
"""The map snapshot cache (Dhavni — US-14, NFR-02): one build per revision, shared by viewers."""

import gzip
import uuid

import pytest
import redis

from app.graph.api import accepts_gzip
from app.graph.snapshot_cache import BUILD_LOCK_SECONDS, SnapshotCache, cache_key
from tests.conftest import InMemorySnapshotStore

KEY = "graph:snapshot:p:0:3"


class Builds:
    def __init__(self, body: bytes = b'{"nodes": []}') -> None:
        self.body = body
        self.count = 0

    def __call__(self) -> bytes:
        self.count += 1
        return self.body


def test_the_first_viewer_builds_and_the_rest_share_it() -> None:
    cache, build = SnapshotCache(InMemorySnapshotStore()), Builds()

    bodies = [cache.get_or_build(KEY, build) for _ in range(5)]

    assert build.count == 1
    assert {gzip.decompress(body) for body in bodies} == {build.body}


def test_a_viewer_waits_for_the_builder_instead_of_building_again() -> None:
    store = InMemorySnapshotStore()
    store.set(f"{KEY}:building", b"someone-else", ex=BUILD_LOCK_SECONDS, nx=True)

    finished = gzip.compress(b'{"built": "elsewhere"}')
    polls: list[float] = []

    def sleep(seconds: float) -> None:
        polls.append(seconds)
        if len(polls) == 3:
            store.set(KEY, finished, ex=60)

    build = Builds()
    body = SnapshotCache(store, sleep=sleep).get_or_build(KEY, build)

    assert body == finished
    assert build.count == 0
    assert len(polls) == 3


def test_a_builder_that_never_finishes_does_not_block_the_viewer() -> None:
    store = InMemorySnapshotStore()
    store.set(f"{KEY}:building", b"someone-else", ex=BUILD_LOCK_SECONDS, nx=True)

    build = Builds()
    body = SnapshotCache(
        store,
        wait_seconds=0.2,
        sleep=lambda _s: None,
    ).get_or_build(KEY, build)

    assert gzip.decompress(body) == build.body
    assert build.count == 1


def test_the_build_lock_is_released_even_when_building_fails() -> None:
    store = InMemorySnapshotStore()
    cache = SnapshotCache(store)

    def broken() -> bytes:
        raise RuntimeError("database went away")

    with pytest.raises(RuntimeError):
        cache.get_or_build(KEY, broken)

    assert store.values == {}

    assert gzip.decompress(
        cache.get_or_build(KEY, Builds(b"ok"))
    ) == b"ok"


def test_a_builder_does_not_release_another_builders_lock() -> None:
    store = InMemorySnapshotStore()
    cache = SnapshotCache(store)
    lock = f"{KEY}:building"
    replacement_token = b"another-builder"

    def build() -> bytes:
        # Simulate the original lock expiring and another builder acquiring it.
        store.set(lock, replacement_token, ex=BUILD_LOCK_SECONDS, nx=False)
        return b'{"nodes": []}'

    cache.get_or_build(KEY, build)

    assert store.get(lock) == replacement_token


def test_without_redis_every_request_builds_its_own_snapshot() -> None:
    class Down(InMemorySnapshotStore):
        def get(self, name: str) -> bytes | None:
            raise redis.ConnectionError("down")

    build = Builds()
    cache = SnapshotCache(Down())

    for _ in range(2):
        assert gzip.decompress(cache.get_or_build(KEY, build)) == build.body

    assert build.count == 2


def test_the_key_separates_projects_revisions_and_the_dismissed_view() -> None:
    project = uuid.uuid4()

    keys = {
        cache_key(project, 1, include_dismissed=False),
        cache_key(project, 2, include_dismissed=False),
        cache_key(project, 1, include_dismissed=True),
        cache_key(uuid.uuid4(), 1, include_dismissed=False),
    }

    assert len(keys) == 4


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("gzip, deflate, br", True),
        ("br;q=1.0, gzip;q=0.8", True),
        ("*", True),
        ("GZIP", True),
        ("", False),
        ("identity", False),
        ("br, deflate", False),
        ("gzip;q=0", False),
        ("gzip; q=0.000", False),
        ("gzip;q=0.0000", False),
        ("*;q=0, gzip;q=1", True),
        ("gzip;q=0, *;q=1", False),
    ],
)
def test_accept_encoding(header: str, expected: bool) -> None:
    assert accepts_gzip(header) is expected
