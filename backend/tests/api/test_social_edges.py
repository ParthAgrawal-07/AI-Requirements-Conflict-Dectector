"""Votes, watch and links routes not driven elsewhere (Madhav — US-53, FR-90, FR-91, DR-19):
reading a requirement's tally, withdrawing a change-request vote, watching a requirement and a
change request on and off, and removing a link through a requirement it does not touch."""

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.permissions import DefaultRole
from app.models import ChangeRequest, Project, Requirement, User
from app.realtime import bus
from tests.analysis_helpers import make_post
from tests.api.conftest import headers_for


@pytest.fixture(autouse=True)
def quiet_bus(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(bus, "get_bus", lambda: bus.InProcessEventBus())
    yield


def url(*parts: object) -> str:
    return "/api/v1/" + "/".join(str(p) for p in parts)


@pytest.fixture
def change_request(db_session: Session, project: Project, user: User) -> ChangeRequest:
    requirement = make_post(db_session, project, user, "x", label="REQ-1")
    row = ChangeRequest(project_id=project.id, requirement_id=requirement.id, number=1,
                        proposer_id=user.id, base_version=1, proposed_body="y",
                        reason="r")  # fmt: skip
    db_session.add(row)
    db_session.commit()
    return row


def test_a_requirement_tally_is_read_with_my_stance(
    client: TestClient, db_session: Session, project: Project, user: User,
    make_user: Callable[..., User],
) -> None:  # fmt: skip
    requirement = make_post(db_session, project, user, "x", label="REQ-1")
    voter = headers_for(make_user(role=DefaultRole.STAKEHOLDER))
    client.put(url("requirements", requirement.id, "vote"), json={"stance": "oppose"},
               headers=voter)  # fmt: skip

    tally = client.get(url("requirements", requirement.id, "votes"), headers=voter)

    assert tally.status_code == 200
    body = tally.json()
    assert (body["support"], body["oppose"], body["mine"]) == (0, 1, "oppose")


def test_a_change_request_vote_is_withdrawn(
    client: TestClient, change_request: ChangeRequest, make_user: Callable[..., User]
) -> None:
    voter = headers_for(make_user(role=DefaultRole.STAKEHOLDER))
    path = url("change-requests", change_request.id, "vote")
    client.put(path, json={"stance": "support"}, headers=voter)

    withdrawn = client.delete(path, headers=voter)

    assert withdrawn.status_code == 200
    assert (withdrawn.json()["support"], withdrawn.json()["mine"]) == (0, None)


def test_watching_a_requirement_is_read_and_stopped(
    client: TestClient, db_session: Session, project: Project, user: User
) -> None:
    requirement = make_post(db_session, project, user, "x", label="REQ-1")
    path = url("requirements", requirement.id, "watch")
    headers = headers_for(user)
    assert client.put(path, headers=headers).json() == {"watching": True, "watchers": 1}

    assert client.get(path, headers=headers).json() == {"watching": True, "watchers": 1}
    assert client.delete(path, headers=headers).json() == {"watching": False, "watchers": 0}
    assert client.get(path, headers=headers).json() == {"watching": False, "watchers": 0}


def test_watching_a_change_request_is_read_started_and_stopped(
    client: TestClient, change_request: ChangeRequest, user: User
) -> None:
    path = url("change-requests", change_request.id, "watch")
    headers = headers_for(user)

    assert client.get(path, headers=headers).json() == {"watching": False, "watchers": 0}
    assert client.put(path, headers=headers).json() == {"watching": True, "watchers": 1}
    assert client.delete(path, headers=headers).json() == {"watching": False, "watchers": 0}


def test_a_link_is_not_removed_through_a_requirement_it_does_not_touch(
    client: TestClient, user: User, make_requirement: Callable[..., Requirement]
) -> None:
    a = make_requirement("a", source_req_id="REQ-1")
    b = make_requirement("b", source_req_id="REQ-2")
    other = make_requirement("c", source_req_id="REQ-3")
    headers = headers_for(user)
    link = client.post(url("requirements", a.id, "links"),
                       json={"target_id": str(b.id), "kind": "refines"},
                       headers=headers).json()  # fmt: skip

    response = client.delete(url("requirements", other.id, "links", link["id"]), headers=headers)

    assert response.status_code == 404
    assert len(client.get(url("requirements", a.id, "links"), headers=headers).json()) == 1
