"""Shared pytest configuration and fixtures (Role 5).

Environment
-----------
Tests never touch the development database: ``DATABASE_URL`` is rewritten to a dedicated
``<db>_test`` database (or ``TEST_DATABASE_URL`` if set) *before* the app is imported.

Integration tests (marked ``integration``) need PostgreSQL with pgvector. If it is
unreachable they are skipped locally; set ``REQUIRE_DB=1`` (CI does) to make that a failure
instead, so a broken service container can never masquerade as a green build.
"""

import os
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session


def _ensure_psycopg2_driver(url_str: str) -> str:
    """Force the psycopg2 driver explicitly.

    A bare "postgresql://" (no driver suffix) lets SQLAlchemy pick whichever PostgreSQL
    DBAPI it resolves to by default — in practice that has been ``psycopg`` (v3, not
    installed) rather than ``psycopg2-binary`` (the one we actually install). Every call
    site that turns a connection string into an Engine routes through this first, rather
    than relying on the string having been normalized exactly once upstream.
    """
    url = make_url(url_str)
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg2")
    return url.render_as_string(hide_password=False)


def _resolve_test_database_url() -> str:
    explicit = os.environ.get("TEST_DATABASE_URL")
    if explicit:
        return _ensure_psycopg2_driver(explicit)

    base = os.environ.get(
        "DATABASE_URL",
        "postgresql://postgres:postgres@localhost:5432/requirements_conflict_detector",
    )

    if base.startswith("postgres://"):
        base = "postgresql://" + base.removeprefix("postgres://")

    url = make_url(_ensure_psycopg2_driver(base))
    return url.set(database=f"{url.database}_test").render_as_string(hide_password=False)


# Must run before anything imports app.core.config (settings are cached on first use).
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET"] = "test-only-secret-not-for-production-use-0123456789abcdef"
os.environ["DATABASE_URL"] = _resolve_test_database_url()
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
# Default runs never call a real model, even with keys in a developer's .env (environment
# variables win over the file). A live test (marker ``llm``) builds its transport with an
# explicitly passed key.
for _key in ("GEMINI_API_KEY", "GROQ_API_KEY", "LLM_API_KEY"):
    os.environ[_key] = ""

from app.core import security  # noqa: E402
from app.core.permissions import DefaultRole  # noqa: E402
from app.models import (  # noqa: E402
    Document,
    DocumentFormat,
    PlatformRole,
    Project,
    ProjectStatus,
    Requirement,
    User,
    Workspace,
)
from app.services.membership import add_member, get_default_role  # noqa: E402
from app.services.users import create_user  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_PASSWORD = "correct-horse-battery-staple"


class InMemorySnapshotStore:
    """SnapshotStore without Redis; TTLs are not enforced."""

    def __init__(self) -> None:
        self.values: dict[str, bytes] = {}

    def get(self, name: str) -> bytes | None:
        return self.values.get(name)

    def set(self, name: str, value: bytes, *, ex: int, nx: bool = False) -> bool:
        if nx and name in self.values:
            return False

        self.values[name] = value
        return True

    def release_lock(self, name: str, token: bytes) -> None:
        if self.values.get(name) == token:
            self.values.pop(name, None)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Anything using the database fixtures is an integration test — mark it automatically."""
    for item in items:
        if {"db_engine", "db_session", "client", "scratch_engine"} & set(
            getattr(item, "fixturenames", ())
        ):
            item.add_marker(pytest.mark.integration)


@pytest.fixture(autouse=True)
def _fast_password_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Argon2 with production parameters costs ~100 ms per hash; use minimal cost in tests."""
    monkeypatch.setattr(
        security, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    )
    security.dummy_password_hash.cache_clear()


@pytest.fixture(autouse=True)
def followups(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, list[str]]]:
    """Tasks the orchestrator queues by name after a run (``analysis.after_run``), recorded
    instead of sent: unit tests have no worker. A test runs them itself when it cares."""
    from app.services import analysis_orchestrator

    sent: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(
        analysis_orchestrator, "send", lambda name, args, **options: sent.append((name, args))
    )

    from app.api.clarifications import celery_app

    monkeypatch.setattr(
        celery_app, "send_task", lambda name, args, **options: sent.append((name, args))
    )
    return sent


# ── Database ─────────────────────────────────────────────────────────────────
def _ensure_database(url_str: str) -> None:
    """Create the target database if it does not exist yet."""
    url = make_url(_ensure_psycopg2_driver(url_str))
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")

    try:
        with admin.connect() as conn:
            exists = conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :n"),
                {"n": url.database},
            )
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        admin.dispose()


def _run_migrations(engine: Engine, revision: str = "head") -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["configure_logger"] = False

    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)


def _reset_schema(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))


@pytest.fixture(scope="session")
def db_engine() -> Iterator[Engine]:
    """A migrated, empty PostgreSQL database. Built with Alembic, so migrations are exercised."""
    url = _ensure_psycopg2_driver(os.environ["DATABASE_URL"])

    try:
        _ensure_database(url)
    except OperationalError as exc:
        message = f"PostgreSQL is not reachable for integration tests: {exc.orig}"
        if os.environ.get("REQUIRE_DB") == "1":
            pytest.fail(message)
        pytest.skip(message)

    engine = create_engine(url)
    _reset_schema(engine)
    _run_migrations(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def scratch_engine() -> Iterator[Engine]:
    """A throw-away empty database, for tests that must migrate up/down themselves."""
    base = make_url(_ensure_psycopg2_driver(os.environ["DATABASE_URL"]))
    name = f"{base.database}_scratch_{uuid.uuid4().hex[:8]}"
    url = base.set(database=name).render_as_string(hide_password=False)

    try:
        _ensure_database(url)
    except OperationalError as exc:
        if os.environ.get("REQUIRE_DB") == "1":
            pytest.fail(f"PostgreSQL is not reachable: {exc.orig}")
        pytest.skip(f"PostgreSQL is not reachable: {exc.orig}")

    engine = create_engine(url)
    yield engine
    engine.dispose()

    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture
def db_session(db_engine: Engine) -> Iterator[Session]:
    """A session inside a transaction that is rolled back after the test.

    ``create_savepoint`` means code under test may call ``session.commit()`` freely — it only
    releases a savepoint; nothing is ever persisted.
    """
    connection = db_engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        autoflush=False,
        expire_on_commit=False,
    )

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


# ── HTTP clients ─────────────────────────────────────────────────────────────
@pytest.fixture
def plain_client() -> Iterator[TestClient]:
    """App client with no database override — for behaviour that never reaches the DB."""
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    """App client whose every request uses the rolled-back test session.

    Rate limits count in a fresh in-memory limiter per test (unless the test installed its own):
    with the shared Redis one, every login of the run would count against the same client
    address, and tests would start failing with 429 depending on what ran before them.
    """
    from app.core.database import get_db
    from app.core.rate_limit import InMemoryRateLimiter, get_rate_limiter
    from app.graph.snapshot_cache import SnapshotCache, get_snapshot_cache
    from app.main import app

    app.dependency_overrides[get_db] = lambda: db_session
    limiter = InMemoryRateLimiter()

    def fresh_limiter() -> InMemoryRateLimiter:
        return limiter

    if get_rate_limiter not in app.dependency_overrides:
        app.dependency_overrides[get_rate_limiter] = fresh_limiter

    snapshot_cache = SnapshotCache(InMemorySnapshotStore())

    def fresh_snapshot_cache() -> SnapshotCache:
        return snapshot_cache

    if get_snapshot_cache not in app.dependency_overrides:
        app.dependency_overrides[get_snapshot_cache] = fresh_snapshot_cache

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)

        if app.dependency_overrides.get(get_rate_limiter) is fresh_limiter:
            app.dependency_overrides.pop(get_rate_limiter)

        if app.dependency_overrides.get(get_snapshot_cache) is fresh_snapshot_cache:
            app.dependency_overrides.pop(get_snapshot_cache)


# ── Factories ────────────────────────────────────────────────────────────────
@pytest.fixture
def workspace(db_session: Session) -> Workspace:
    ws = Workspace(name=f"Workspace {uuid.uuid4().hex[:8]}")
    db_session.add(ws)
    db_session.commit()
    return ws


@pytest.fixture
def make_workspace(db_session: Session) -> Callable[..., Workspace]:
    """Another tenant: a workspace that the default test users are *not* members of."""

    def factory(name: str | None = None) -> Workspace:
        ws = Workspace(name=name or f"Workspace {uuid.uuid4().hex[:8]}")
        db_session.add(ws)
        db_session.commit()
        return ws

    return factory


@pytest.fixture
def make_project(
    db_session: Session,
    workspace: Workspace,
) -> Callable[..., Project]:
    def factory(
        *,
        workspace: Workspace = workspace,
        name: str | None = None,
        status: ProjectStatus = ProjectStatus.ACTIVE,
    ) -> Project:
        project = Project(
            workspace_id=workspace.id,
            name=name or f"Project {uuid.uuid4().hex[:8]}",
            status=status,
        )
        db_session.add(project)
        db_session.commit()
        return project

    return factory


@pytest.fixture
def project(make_project: Callable[..., Project]) -> Project:
    """An *active* project in the default test workspace (most tests are not about Setup)."""
    return make_project()


@pytest.fixture
def make_user(
    db_session: Session,
    workspace: Workspace,
) -> Callable[..., User]:
    """Create a user and, unless ``role=None``, an active membership with a default role.

    ``role`` is a default role *name* used only to pick the role row to assign — the code under
    test checks permissions, never role names.
    """

    def factory(
        *,
        role: DefaultRole | None = DefaultRole.BUSINESS_ANALYST,
        workspace: Workspace = workspace,
        email: str | None = None,
        password: str = TEST_PASSWORD,
        is_active: bool = True,
        platform_role: PlatformRole | None = None,
    ) -> User:
        user = create_user(
            db_session,
            email=email or f"user-{uuid.uuid4().hex[:8]}@example.com",
            password=password,
            full_name="Test User",
            platform_role=platform_role,
        )

        if role is not None:
            add_member(
                db_session,
                workspace_id=workspace.id,
                user_id=user.id,
                role_id=get_default_role(db_session, role).id,
            )

        if not is_active:
            user.is_active = False
            db_session.commit()

        return user

    return factory


@pytest.fixture
def user(make_user: Callable[..., User]) -> User:
    return make_user()


@pytest.fixture
def make_requirement(
    db_session: Session,
    project: Project,
    user: User,
) -> Callable[..., Requirement]:
    document = Document(
        workspace_id=project.workspace_id,
        project_id=project.id,
        uploaded_by=user.id,
        filename="srs.docx",
        format=DocumentFormat.DOCX,
        size_bytes=1024,
        sha256="0" * 64,
        storage_path="/data/uploads/srs.docx",
    )
    db_session.add(document)
    db_session.commit()

    def factory(
        body: str = "The system shall log every login attempt.",
        **kwargs: object,
    ) -> Requirement:
        requirement = Requirement(
            document_id=document.id,
            project_id=project.id,
            body=body,
            **kwargs,
        )
        db_session.add(requirement)
        db_session.commit()
        return requirement

    return factory


@pytest.fixture
def auth_headers(user: User) -> dict[str, str]:
    token, _ = security.create_access_token(user.id)
    return {"Authorization": f"Bearer {token}"}


# ── Sample data ──────────────────────────────────────────────────────────────
@pytest.fixture(scope="session")
def sample_srs_path() -> Path:
    """Path to the labeled benchmark SRS used by ingestion/classification tests.

    ``sample_docs/`` is the canonical folder for sample documents.
    """
    path = BACKEND_DIR.parent / "sample_docs" / "planted_conflicts" / "srs_v1.md"

    if not path.exists():
        # Inside the backend container only backend/ is mounted, so the repo root is absent.
        pytest.skip(f"Sample SRS not found at {path}")

    return path
