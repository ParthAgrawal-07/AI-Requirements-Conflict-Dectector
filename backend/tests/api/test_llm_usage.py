"""AI usage routes (NFR-28, US-31): calls used and left, the log, and the client's recording."""

import contextlib
import uuid
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.classification.budget import BudgetExceededError, CountingBudget
from app.classification.llm_client import FakeTransport, LLMClient
from app.core.permissions import DefaultRole
from app.models import LLMUsage, Project, User, Workspace
from tests.api.conftest import headers_for

API = "/api/v1"


def _add(db: Session, project: Project, status: str = "ok", n: int = 1) -> None:
    for _ in range(n):
        db.add(
            LLMUsage(
                project_id=project.id,
                model="gemini/x",
                status=status,
                input_tokens=0 if status == "blocked" else 40,
                output_tokens=0 if status == "blocked" else 10,
            )
        )
    db.commit()


def test_a_member_sees_calls_used_and_left(
    client: TestClient, db_session: Session, project: Project, make_user: Callable[..., User]
) -> None:
    project.llm_budget_monthly_calls = 10
    _add(db_session, project, n=3)
    _add(db_session, project, status="blocked", n=2)
    viewer = make_user(role=DefaultRole.VIEWER)

    response = client.get(f"{API}/projects/{project.id}/llm-usage", headers=headers_for(viewer))

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["limit"], body["used"], body["remaining"], body["blocked"]) == (10, 3, 7, 2)
    assert body["input_tokens"] == 120 and body["exhausted"] is False


def test_the_allowance_is_reported_finished(
    client: TestClient, db_session: Session, project: Project, make_user: Callable[..., User]
) -> None:
    project.llm_budget_monthly_calls = 2
    _add(db_session, project, n=2)
    viewer = make_user(role=DefaultRole.VIEWER)

    body = client.get(f"{API}/projects/{project.id}/llm-usage", headers=headers_for(viewer)).json()

    assert body["exhausted"] is True and body["remaining"] == 0


def test_the_log_is_for_managers_only(
    client: TestClient, db_session: Session, project: Project, make_user: Callable[..., User]
) -> None:
    _add(db_session, project, n=2)
    url = f"{API}/projects/{project.id}/llm-usage/log"

    forbidden = client.get(url, headers=headers_for(make_user(role=DefaultRole.VIEWER)))
    allowed = client.get(url, headers=headers_for(make_user(role=DefaultRole.PROJECT_MANAGER)))

    assert forbidden.status_code == 403
    assert allowed.status_code == 200 and len(allowed.json()) == 2


def test_a_non_member_gets_404(
    client: TestClient,
    project: Project,
    workspace: Workspace,
    make_user: Callable[..., User],
    make_workspace: Callable[..., Workspace],
) -> None:
    outsider = headers_for(make_user(role=DefaultRole.OWNER, workspace=make_workspace()))
    for path in (
        f"/projects/{project.id}/llm-usage",
        f"/projects/{project.id}/llm-usage/log",
        f"/workspaces/{workspace.id}/llm-usage",
    ):
        assert client.get(API + path, headers=outsider).status_code == 404


def test_the_workspace_total_adds_up_its_projects(
    client: TestClient,
    db_session: Session,
    project: Project,
    workspace: Workspace,
    make_user: Callable[..., User],
) -> None:
    _add(db_session, project, n=2)
    viewer = make_user(role=DefaultRole.VIEWER)

    body = client.get(
        f"{API}/workspaces/{workspace.id}/llm-usage", headers=headers_for(viewer)
    ).json()

    assert body["used"] == 2 and any(p["project_id"] == str(project.id) for p in body["projects"])


def test_the_client_reports_ok_and_blocked_calls() -> None:
    seen: list[tuple[uuid.UUID | None, str, int, int]] = []
    client = LLMClient(
        FakeTransport(["reply text", "unused"]),
        CountingBudget(1),
        lambda pid, _model, status, tin, tout: seen.append((pid, status, tin, tout)),
    )
    project_id = uuid.uuid4()
    client.complete_text("sys", "hello", project_id=project_id)
    with contextlib.suppress(BudgetExceededError):
        client.complete_text("sys", "again", project_id=project_id)

    assert [row[1] for row in seen] == ["ok", "blocked"]
    assert seen[0][2] > 0 and seen[1][2:] == (0, 0)
