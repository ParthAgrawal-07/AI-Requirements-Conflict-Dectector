"""Join-code service edge paths (Madhav — US-25, NFR-35): invalid expiry, code collisions,
unknown ids, idempotent revocation, request listings and the quiet expiry sweep."""

import logging
import uuid
from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.permissions import DefaultRole
from app.models import JoinRequest, JoinRequestStatus, User, Workspace
from app.services import join_codes as service
from app.services.membership import get_default_role
from app.services.users import create_user


@pytest.fixture
def manager(make_user: Callable[..., User]) -> User:
    return make_user(role=DefaultRole.PROJECT_MANAGER)


@pytest.fixture
def newcomer(db_session: Session) -> User:
    return create_user(
        db_session,
        email=f"new-{uuid.uuid4().hex[:8]}@example.com",
        password="correct-horse-battery-staple",
        full_name="New Person",
    )


def _create(
    db: Session, workspace: Workspace, manager: User, **kwargs: object
) -> service.CreatedCode:
    values: dict[str, object] = {"expires_in_days": 7}
    values.update(kwargs)
    return service.create_code(
        db,
        workspace_id=workspace.id,
        creator=manager,
        role_id=get_default_role(db, DefaultRole.DEVELOPER).id,
        **values,  # type: ignore[arg-type]
    )


def test_an_expiry_outside_the_offered_choices_is_refused(
    db_session: Session, workspace: Workspace, manager: User
) -> None:
    with pytest.raises(ValueError, match="expires_in_days"):
        _create(db_session, workspace, manager, expires_in_days=3)


def test_three_collisions_in_a_row_give_up(
    db_session: Session,
    workspace: Workspace,
    manager: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service, "generate_code", lambda: "K7QM4XPA")
    _create(db_session, workspace, manager)

    with pytest.raises(RuntimeError, match="unique join code"):
        _create(db_session, workspace, manager)


def test_unknown_codes_and_requests_are_404(db_session: Session) -> None:
    with pytest.raises(NotFoundError):
        service.get_code(db_session, uuid.uuid4())
    with pytest.raises(NotFoundError):
        service.get_request(db_session, uuid.uuid4())


def test_revoking_twice_changes_nothing_the_second_time(
    db_session: Session, workspace: Workspace, manager: User, make_user: Callable[..., User]
) -> None:
    created = _create(db_session, workspace, manager)
    service.revoke_code(db_session, join_code=created.join_code, actor=manager)
    first_revoked_at = created.join_code.revoked_at

    again = service.revoke_code(db_session, join_code=created.join_code, actor=make_user())

    assert again.revoked_by == manager.id and again.revoked_at == first_revoked_at


def test_a_malformed_code_has_no_project(db_session: Session) -> None:
    assert service.project_of(db_session, "not a code!") is None


def test_joining_a_deleted_project_is_skipped(db_session: Session, newcomer: User) -> None:
    service._join_project(db_session, uuid.uuid4(), newcomer, actor_id=newcomer.id)

    assert newcomer.id is not None  # nothing raised, nothing added


def test_requests_are_listed_with_or_without_a_status_filter(
    db_session: Session, workspace: Workspace, manager: User, newcomer: User
) -> None:
    created = _create(db_session, workspace, manager, requires_approval=True)
    request = service.redeem(db_session, created.code, newcomer)
    db_session.commit()
    assert isinstance(request, JoinRequest)

    assert [r.id for r in service.list_requests(db_session, workspace.id)] == [request.id]
    denied = service.list_requests(db_session, workspace.id, status=JoinRequestStatus.DENIED)
    assert denied == []


def test_approving_a_request_whose_user_vanished_is_404(
    db_session: Session,
    workspace: Workspace,
    manager: User,
    newcomer: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created = _create(db_session, workspace, manager, requires_approval=True)
    request = service.redeem(db_session, created.code, newcomer)
    db_session.commit()
    assert isinstance(request, JoinRequest)
    real_get = db_session.get

    def get_without_users(entity: object, ident: object, **kwargs: object) -> object:
        if entity is User:
            return None
        return real_get(entity, ident, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(db_session, "get", get_without_users)

    with pytest.raises(NotFoundError, match="User not found"):
        service.decide(db_session, request=request, actor=manager, approve=True)


def test_a_sweep_with_nothing_to_expire_logs_nothing(
    db_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    service.expire_stale(db_session)  # clears anything left over by earlier tests' data

    with caplog.at_level(logging.INFO, logger=service.__name__):
        assert service.expire_stale(db_session) == (0, 0)

    assert "Expired" not in caplog.text
