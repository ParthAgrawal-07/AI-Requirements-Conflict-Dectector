"""Join-code routes not driven elsewhere (Madhav — US-25, FR-44, FR-79): a project code needs
``joincode.manage`` in that project, a signed-in user's code that needs approval answers 202 with
the request, and a manager reads one request and its decision."""

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.permissions import DefaultRole
from app.core.rate_limit import InMemoryRateLimiter, get_rate_limiter
from app.models import JoinCode, Project, ProjectMember, User, Workspace
from app.services.membership import get_default_role
from tests.api.conftest import headers_for

API = "/api/v1"


@pytest.fixture
def limiter(client: TestClient) -> Iterator[InMemoryRateLimiter]:
    from app.main import app

    limiter = InMemoryRateLimiter()
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    try:
        yield limiter
    finally:
        app.dependency_overrides.pop(get_rate_limiter, None)


@pytest.fixture
def manager(make_user: Callable[..., User]) -> User:
    return make_user(role=DefaultRole.PROJECT_MANAGER)


def _create(
    client: TestClient, db: Session, workspace: Workspace, actor: User, **body: object
) -> dict[str, object]:
    payload: dict[str, object] = {"role_id": str(get_default_role(db, DefaultRole.DEVELOPER).id)}
    payload.update(body)
    response = client.post(
        f"{API}/workspaces/{workspace.id}/join-codes", json=payload, headers=headers_for(actor)
    )
    result: dict[str, object] = {**response.json(), "http_status": response.status_code}
    return result


def test_a_project_code_needs_the_permission_inside_that_project(
    client: TestClient,
    db_session: Session,
    workspace: Workspace,
    project: Project,
    manager: User,
) -> None:
    viewer = get_default_role(db_session, DefaultRole.VIEWER)
    db_session.add(
        ProjectMember(project_id=project.id, user_id=manager.id, role_override_id=viewer.id)
    )
    db_session.commit()

    refused = _create(client, db_session, workspace, manager, project_id=str(project.id))

    assert refused["http_status"] == 403
    assert db_session.query(JoinCode).count() == 0
    workspace_code = _create(client, db_session, workspace, manager)
    assert workspace_code["http_status"] == 201  # the workspace role still allows workspace codes


def test_a_signed_in_user_with_an_approval_code_waits_and_the_manager_reads_the_request(
    client: TestClient,
    db_session: Session,
    workspace: Workspace,
    manager: User,
    make_user: Callable[..., User],
    make_workspace: Callable[..., Workspace],
    limiter: InMemoryRateLimiter,
) -> None:
    created = _create(client, db_session, workspace, manager, requires_approval=True)
    elsewhere = make_user(role=DefaultRole.DEVELOPER, workspace=make_workspace())

    joined = client.post(
        f"{API}/join", json={"code": created["code"]}, headers=headers_for(elsewhere)
    )

    assert joined.status_code == 202
    body = joined.json()
    assert (body["status"], body["workspace_id"], body["project_id"]) == (
        "pending_approval",
        str(workspace.id),
        None,
    )
    request_url = (
        f"{API}/workspaces/{workspace.id}/join-requests/{body['join_request_id']}/decision"
    )
    read = client.get(request_url, headers=headers_for(manager))
    assert read.status_code == 200
    assert (read.json()["id"], read.json()["status"]) == (body["join_request_id"], "pending")
    assert read.json()["user"]["email"] == elsewhere.email
