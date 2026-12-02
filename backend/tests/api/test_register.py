"""Open sign-up with e-mail verification (Parth — ADR-37, FR-43).

``POST /auth/register`` e-mails a link and stores a pending registration; ``POST
/auth/register/verify`` turns the link's token into the account plus a new workspace it owns.
Without ``OPEN_SIGNUP_ENABLED`` both routes are 404 and sign-up stays invite-only (SX-02).
"""

import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.mail import Mail, get_mailer
from app.models import (
    AuditAction,
    AuditLog,
    Membership,
    PendingRegistration,
    Role,
    User,
    Workspace,
)
from app.services import registration
from tests.conftest import TEST_PASSWORD

REGISTER = "/api/v1/auth/register"
VERIFY = "/api/v1/auth/register/verify"
OPTIONS = "/api/v1/auth/signup-options"
LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"


class InMemoryMailer:
    def __init__(self) -> None:
        self.sent: list[Mail] = []

    def send(self, mail: Mail) -> None:
        self.sent.append(mail)


@pytest.fixture
def outbox() -> InMemoryMailer:
    return InMemoryMailer()


@pytest.fixture
def api(
    client: TestClient, outbox: InMemoryMailer, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """Open sign-up on, mail captured (``client`` already counts rate limits per test)."""
    from app.main import app

    monkeypatch.setattr(get_settings(), "open_signup_enabled", True)
    monkeypatch.setattr(get_settings(), "app_base_url", "https://rcd.example/")
    app.dependency_overrides[get_mailer] = lambda: outbox
    try:
        yield client
    finally:
        app.dependency_overrides.pop(get_mailer, None)


def body(**overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "email": "founder@acme.example",
        "password": TEST_PASSWORD,
        "full_name": "Asha Founder",
        "workspace_name": "Acme Payments",
    }
    values.update(overrides)
    return values


def count(db: Session, model: Any) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def token_in(mail: Mail) -> str:
    match = re.search(r"https://rcd\.example/verify-email\?token=([\w-]+)", mail.body)
    assert match, "the e-mail carries a verification link"
    return match.group(1)


def register_and_get_token(api: TestClient, outbox: InMemoryMailer, **overrides: object) -> str:
    assert api.post(REGISTER, json=body(**overrides)).status_code == 202
    return token_in(outbox.sent[-1])


class TestSignupOptions:
    def test_reports_open_sign_up_off_by_default(self, client: TestClient) -> None:
        response = client.get(OPTIONS)  # no Authorization header: the sign-in screen asks
        assert response.status_code == 200
        assert response.json() == {"open_signup": False}

    def test_reports_open_sign_up_on_when_enabled(self, api: TestClient) -> None:
        assert api.get(OPTIONS).json() == {"open_signup": True}


class TestOpenSignupDisabled:
    def test_both_steps_are_404_and_nothing_is_stored(
        self, client: TestClient, db_session: Session
    ) -> None:
        assert client.post(REGISTER, json=body()).status_code == 404
        assert client.post(VERIFY, json={"token": "anything"}).status_code == 404
        assert count(db_session, PendingRegistration) == 0


class TestRegister:
    def test_a_new_address_gets_a_link_and_no_account_yet(
        self, api: TestClient, db_session: Session, outbox: InMemoryMailer
    ) -> None:
        users = count(db_session, User)

        response = api.post(REGISTER, json=body())

        assert response.status_code == 202
        assert response.json() == {"status": "verification_sent", "expires_in_hours": 24}
        assert count(db_session, User) == users  # nothing exists until the link is used
        (mail,) = outbox.sent
        assert mail.to == "founder@acme.example"
        token = token_in(mail)  # the trailing slash of APP_BASE_URL is not doubled
        pending = db_session.scalars(select(PendingRegistration)).one()
        assert pending.email == "founder@acme.example"
        assert pending.workspace_name == "Acme Payments"
        assert token not in pending.token_hash  # only a hash of the token is stored
        assert TEST_PASSWORD not in pending.hashed_password
        assert pending.expires_at > datetime.now(UTC) + timedelta(hours=23)

    def test_an_existing_address_gets_the_same_answer_and_a_sign_in_note(
        self, api: TestClient, db_session: Session, outbox: InMemoryMailer, user: User
    ) -> None:
        fresh = api.post(REGISTER, json=body(email="someone.new@acme.example"))
        existing = api.post(REGISTER, json=body(email=user.email.upper()))

        assert (existing.status_code, existing.json()) == (fresh.status_code, fresh.json())
        note = outbox.sent[-1]
        assert note.to == user.email
        assert "already" in note.subject and "/login" in note.body and "token" not in note.body
        assert count(db_session, PendingRegistration) == 1  # only the new address's

    def test_existing_and_new_addresses_cost_the_same_password_hashing(
        self, api: TestClient, user: User, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.core import security

        hashed: list[str] = []

        def counting_hash(password: str) -> str:
            hashed.append(password)
            return security.hash_password(password)

        monkeypatch.setattr(registration, "hash_password", counting_hash)
        api.post(REGISTER, json=body(email=user.email))
        existing, hashed[:] = len(hashed), []
        api.post(REGISTER, json=body(email="fresh@acme.example"))

        assert existing == len(hashed) == 1

    def test_a_weak_password_is_rejected_and_nothing_is_sent(
        self, api: TestClient, db_session: Session, outbox: InMemoryMailer
    ) -> None:
        response = api.post(REGISTER, json=body(password="short"))

        assert response.status_code == 400
        assert response.json()["error"]["code"] == "weak_password"
        assert count(db_session, PendingRegistration) == 0
        assert outbox.sent == []

    @pytest.mark.parametrize(
        "payload",
        [
            body(workspace_name=""),
            body(workspace_name="   "),
            body(full_name="  "),
            body(email="not-an-email"),
            body(workspace_name="x" * 121),
            {k: v for k, v in body().items() if k != "workspace_name"},
        ],
    )
    def test_invalid_input_is_a_422(
        self, api: TestClient, outbox: InMemoryMailer, payload: dict[str, object]
    ) -> None:
        assert api.post(REGISTER, json=payload).status_code == 422
        assert outbox.sent == []

    def test_expired_requests_are_cleared_on_the_next_registration(
        self, api: TestClient, db_session: Session, outbox: InMemoryMailer
    ) -> None:
        register_and_get_token(api, outbox, email="old@acme.example")
        db_session.execute(
            update(PendingRegistration).values(expires_at=datetime.now(UTC) - timedelta(hours=1))
        )
        register_and_get_token(api, outbox, email="new@acme.example")

        emails = db_session.scalars(select(PendingRegistration.email)).all()
        assert emails == ["new@acme.example"]


class TestVerify:
    def test_the_link_creates_the_account_and_a_workspace_it_owns_and_signs_it_in(
        self, api: TestClient, db_session: Session, outbox: InMemoryMailer
    ) -> None:
        token = register_and_get_token(api, outbox)

        response = api.post(VERIFY, json={"token": token})

        assert response.status_code == 201
        data = response.json()
        assert data["join_status"] == "joined"
        assert data["user"]["email"] == "founder@acme.example"
        assert data["user"]["full_name"] == "Asha Founder"
        assert data["user"]["platform_role"] is None  # never a platform admin
        assert "rcd_refresh=" in response.headers["set-cookie"]
        workspace = db_session.get(Workspace, data["workspace_id"])
        assert workspace is not None
        assert workspace.name == "Acme Payments"
        user = db_session.scalars(select(User).where(User.email == "founder@acme.example")).one()
        membership = db_session.scalars(
            select(Membership).where(Membership.user_id == user.id)
        ).one()
        assert membership.workspace_id == workspace.id
        assert db_session.get(Role, membership.role_id).name == "Owner"  # type: ignore[union-attr]
        audit = db_session.scalars(
            select(AuditLog).where(
                AuditLog.workspace_id == workspace.id,
                AuditLog.action == AuditAction.WORKSPACE_CREATED,
            )
        ).one()
        assert audit.actor_id == user.id
        assert count(db_session, PendingRegistration) == 0

        me = api.get(ME, headers={"Authorization": f"Bearer {data['access_token']}"}).json()
        assert [(m["workspace_name"], m["role"]["name"]) for m in me["memberships"]] == [
            ("Acme Payments", "Owner")
        ]

    def test_the_password_chosen_at_registration_signs_in(
        self, api: TestClient, outbox: InMemoryMailer
    ) -> None:
        api.post(VERIFY, json={"token": register_and_get_token(api, outbox)})

        login = api.post(
            LOGIN, data={"username": "founder@acme.example", "password": TEST_PASSWORD}
        )
        assert login.status_code == 200

    def test_a_link_works_once(self, api: TestClient, outbox: InMemoryMailer) -> None:
        token = register_and_get_token(api, outbox)
        assert api.post(VERIFY, json={"token": token}).status_code == 201

        again = api.post(VERIFY, json={"token": token})

        assert again.status_code == 400
        assert again.json()["error"]["code"] == "verification_invalid"

    def test_an_expired_link_creates_nothing(
        self, api: TestClient, db_session: Session, outbox: InMemoryMailer
    ) -> None:
        token = register_and_get_token(api, outbox)
        db_session.execute(
            update(PendingRegistration).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        users = count(db_session, User)

        response = api.post(VERIFY, json={"token": token})

        assert response.json()["error"]["code"] == "verification_invalid"
        assert count(db_session, User) == users

    def test_an_unknown_link_is_the_same_error(self, api: TestClient) -> None:
        response = api.post(VERIFY, json={"token": "not-a-real-token"})
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "verification_invalid"

    def test_someone_using_your_address_cannot_block_or_take_over_your_sign_up(
        self, api: TestClient, db_session: Session, outbox: InMemoryMailer
    ) -> None:
        """The squatter's link goes to the owner's inbox; the owner registers anyway."""
        squatter_token = register_and_get_token(
            api, outbox, full_name="Mallory", workspace_name="Squat", password="x" * 12 + "Mallory"
        )
        owner_token = register_and_get_token(api, outbox)

        assert api.post(VERIFY, json={"token": owner_token}).status_code == 201
        user = db_session.scalars(select(User).where(User.email == "founder@acme.example")).one()
        assert user.full_name == "Asha Founder"
        assert api.post(VERIFY, json={"token": squatter_token}).status_code == 400
        assert count(db_session, Workspace) == 1  # only the owner's new workspace

    def test_an_address_registered_another_way_meanwhile_is_refused(
        self,
        api: TestClient,
        db_session: Session,
        outbox: InMemoryMailer,
        make_user: Any,
    ) -> None:
        token = register_and_get_token(api, outbox)
        make_user(email="founder@acme.example")  # e.g. joined with a code before clicking
        workspaces = count(db_session, Workspace)

        response = api.post(VERIFY, json={"token": token})

        assert response.status_code == 400
        assert response.json()["error"]["code"] == "signup_refused"
        assert "sign in" in response.json()["error"]["message"].lower()
        assert count(db_session, Workspace) == workspaces

    def test_a_failure_while_creating_the_workspace_creates_no_account(
        self,
        api: TestClient,
        db_session: Session,
        outbox: InMemoryMailer,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        token = register_and_get_token(api, outbox)

        def broken(*args: object, **kwargs: object) -> Workspace:
            raise RuntimeError("database went away")

        monkeypatch.setattr(registration, "create_workspace", broken)
        users = count(db_session, User)

        with pytest.raises(RuntimeError):
            api.post(VERIFY, json={"token": token})

        assert count(db_session, User) == users

    def test_same_workspace_name_as_another_tenant_is_a_separate_workspace(
        self, api: TestClient, outbox: InMemoryMailer, workspace: Workspace
    ) -> None:
        token = register_and_get_token(api, outbox, workspace_name=workspace.name)
        data = api.post(VERIFY, json={"token": token}).json()
        assert data["workspace_id"] != str(workspace.id)


class TestOpenSignupRateLimit:
    def test_the_sixth_registration_per_minute_from_one_address_is_429(
        self, api: TestClient
    ) -> None:
        limit = get_settings().signup_attempts_per_minute
        for i in range(limit):
            assert api.post(REGISTER, json=body(email=f"org{i}@example.com")).status_code == 202

        response = api.post(REGISTER, json=body(email="one-more@example.com"))

        assert response.status_code == 429
        assert response.json()["error"]["code"] == "too_many_requests"

    def test_shares_its_budget_with_join_code_sign_up(self, api: TestClient) -> None:
        limit = get_settings().signup_attempts_per_minute
        for i in range(limit):
            attempt = {
                "email": f"c{i}@example.com",
                "password": TEST_PASSWORD,
                "full_name": "Coder",
                "code": "NOT-A-CODE",
            }
            assert api.post("/api/v1/auth/signup", json=attempt).status_code == 400

        assert api.post(REGISTER, json=body()).status_code == 429
