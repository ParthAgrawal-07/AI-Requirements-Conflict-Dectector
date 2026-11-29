"""Tenant isolation over every route (Affan — Sprint 6 security pass; US-27, FR-37, NFR-11).

``tests/api/test_access_invariants.py`` proves that each route *declares* an access rule. This
module proves the rule *holds* with real data: a workspace A full of resources — a requirement,
its finding, clarification and suggestion, a change request, issue, baseline, map snapshot,
updated SRS, human link, channel and message, decision rule, join code — and an outsider who
owns another workspace, B, with every permission there. The outsider calls **every** tenant route
with A's real IDs and must get **404** each time (not a member → 404, never 403 or data).

The sweep reads the routes from the app, so a route added later is covered without anyone
extending a list. A path parameter this module cannot fill with a real resource fails the test,
so a new resource type is noticed.
"""

import hashlib
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.permissions import DefaultRole
from app.models import (
    AnalysisRun,
    AnalysisRunStatus,
    AnalysisScope,
    Baseline,
    ChangeRequest,
    Channel,
    Clarification,
    DecisionRule,
    Finding,
    FindingCategory,
    Issue,
    JoinCode,
    JoinRequest,
    JoinRequestStatus,
    Message,
    MessageKind,
    OwnershipRequest,
    Project,
    Requirement,
    RequirementLink,
    SrsDocument,
    Suggestion,
    User,
    Workspace,
)
from app.models.graph import GraphState
from app.services.membership import get_default_role
from tests.api.conftest import headers_for
from tests.api.test_access_invariants import AUTHENTICATED_ONLY, PUBLIC, _api_routes

pytestmark = pytest.mark.integration

PARAM = re.compile(r"{(\w+)}")


@dataclass
class Victim:
    ids: dict[str, uuid.UUID | str]
    owner: User


@pytest.fixture
def victim(
    db_session: Session,
    workspace: Workspace,
    project: Project,
    make_user: Callable[..., User],
    make_requirement: Callable[..., Requirement],
) -> Victim:
    """Workspace A with one of every resource a route can address."""
    owner = make_user(role=DefaultRole.OWNER)
    applicant = make_user(role=None)
    role = get_default_role(db_session, DefaultRole.DEVELOPER)
    first = make_requirement("Sessions shall expire after 30 minutes.", source_req_id="REQ-1")
    second = make_requirement("Sessions shall expire after 5 minutes.", source_req_id="REQ-2")
    now = datetime.now(UTC)

    finding = Finding(project_id=project.id, requirement_id=first.id,
                      category=FindingCategory.CONFLICTING, confidence=0.9, rationale="r",
                      original_ai_output={})  # fmt: skip
    run = AnalysisRun(project_id=project.id, scope=AnalysisScope.REQUIREMENT, subject_id=first.id,
                      status=AnalysisRunStatus.DONE, finished_at=now)  # fmt: skip
    change = ChangeRequest(project_id=project.id, requirement_id=first.id, number=1,
                           proposer_id=owner.id, base_version=1, proposed_body="x",
                           reason="Clearer")  # fmt: skip
    issue = Issue(project_id=project.id, number=1, title="Timeout", author_id=owner.id)
    baselines = [Baseline(project_id=project.id, label=f"v1.{n}", baseline_revision=n,
                          requirement_count=2) for n in range(2)]  # fmt: skip
    srs = [
        SrsDocument(project_id=project.id, baseline_revision=0, status="draft") for _ in range(2)
    ]
    channel = Channel(project_id=project.id, name="requirements")
    rule = DecisionRule(project_id=project.id, name="Owners decide", owner_kind="requirement_owner")
    code = JoinCode(workspace_id=workspace.id, code_hash=hashlib.sha256(b"x").hexdigest(),
                    code_hint="ABCD", role_id=role.id, created_by=owner.id,
                    expires_at=now + timedelta(days=1))  # fmt: skip
    db_session.add_all([finding, run, change, issue, *baselines, *srs, channel, rule, code])
    db_session.flush()
    message = Message(channel_id=channel.id, kind=MessageKind.CHAT, body="hello",
                      author_id=owner.id)  # fmt: skip
    snapshot = GraphState(project_id=project.id, nodes=[], edges=[], captured_at=now,
                          baseline_revision=0, graph_revision=0)  # fmt: skip
    link = RequirementLink(project_id=project.id, source_id=first.id, target_id=second.id,
                           kind="depends_on", created_by=owner.id)  # fmt: skip
    clarification = Clarification(finding_id=finding.id, question="Which limit applies?")
    suggestion = Suggestion(finding_id=finding.id, project_id=project.id, category="Conflicting")
    join_request = JoinRequest(workspace_id=workspace.id, join_code_id=code.id,
                               user_id=applicant.id, status=JoinRequestStatus.PENDING,
                               role_id=role.id)  # fmt: skip
    ownership = OwnershipRequest(requirement_id=first.id, requester_id=owner.id)
    db_session.add_all(
        [message, snapshot, link, clarification, suggestion, join_request, ownership]
    )
    db_session.commit()

    ids: dict[str, uuid.UUID | str] = {
        "workspace_id": workspace.id,
        "project_id": project.id,
        "document_id": first.document_id,
        "requirement_id": first.id,
        "finding_id": finding.id,
        "analysis_run_id": run.id,
        "change_request_id": change.id,
        "issue_id": issue.id,
        "baseline_id": baselines[0].id,
        "other_baseline_id": baselines[1].id,
        "srs_id": srs[0].id,
        "other_srs_id": srs[1].id,
        "graph_snapshot_id": snapshot.id,
        "link_id": link.id,
        "channel_id": channel.id,
        "message_id": message.id,
        "clarification_id": clarification.id,
        "suggestion_id": suggestion.id,
        "decision_rule_id": rule.id,
        "join_code_id": code.id,
        "join_request_id": join_request.id,
        "ownership_request_id": ownership.id,
        "role_id": role.id,
        "user_id": owner.id,
        "key": "1.1_purpose",  # an SRS section key, under srs_id
    }
    return Victim(ids=ids, owner=owner)


@pytest.fixture
def outsider(make_workspace: Callable[..., Workspace], make_user: Callable[..., User]) -> User:
    """Owns workspace B — every permission there, none in A."""
    return make_user(role=DefaultRole.OWNER, workspace=make_workspace())


def _tenant_routes() -> list[tuple[str, str]]:
    allowed = PUBLIC | AUTHENTICATED_ONLY
    return [
        (method, route.path)
        for method, route in _api_routes()
        if (method, route.path) not in allowed and PARAM.search(route.path)
    ]


def test_every_path_parameter_is_filled_with_a_real_resource(victim: Victim) -> None:
    unknown = {
        name for _, path in _tenant_routes() for name in PARAM.findall(path)
    } - victim.ids.keys()
    assert not unknown, (
        f"New path parameter(s) {sorted(unknown)}: add a real resource to the victim fixture "
        "so the isolation sweep covers the new routes."
    )


def test_an_outsider_gets_404_from_every_tenant_route(
    client: TestClient, victim: Victim, outsider: User
) -> None:
    headers = headers_for(outsider)
    leaks: list[str] = []
    routes = _tenant_routes()
    for method, path in routes:
        url = PARAM.sub(lambda m: str(victim.ids[m.group(1)]), path)
        body = {} if method in {"POST", "PUT", "PATCH"} else None
        response = client.request(method, url, headers=headers, json=body)
        if response.status_code != 404:
            leaks.append(f"{method} {path} → {response.status_code}")
    assert len(routes) > 100, "the sweep found too few routes — is it reading the real app?"
    assert not leaks, "Another workspace's resources must be invisible (404):\n  " + "\n  ".join(
        leaks
    )


def test_the_victim_still_reaches_their_own_resources(client: TestClient, victim: Victim) -> None:
    """The sweep's 404s come from isolation, not from broken IDs."""
    headers = headers_for(victim.owner)
    for path in (
        f"/api/v1/projects/{victim.ids['project_id']}/requirements",
        f"/api/v1/requirements/{victim.ids['requirement_id']}",
        f"/api/v1/findings/{victim.ids['finding_id']}",
        f"/api/v1/change-requests/{victim.ids['change_request_id']}",
        f"/api/v1/requirements/{victim.ids['requirement_id']}/timeline",
        f"/api/v1/projects/{victim.ids['project_id']}/graph/revisions",
    ):
        assert client.get(path, headers=headers).status_code == 200, path


def test_a_404_says_nothing_about_whether_the_resource_exists(
    client: TestClient, victim: Victim, outsider: User
) -> None:
    headers = headers_for(outsider)
    real = client.get(f"/api/v1/findings/{victim.ids['finding_id']}", headers=headers)
    made_up = client.get(f"/api/v1/findings/{uuid.uuid4()}", headers=headers)
    assert real.status_code == made_up.status_code == 404
    shape = [
        {k: v for k, v in r.json()["error"].items() if k != "request_id"} for r in (real, made_up)
    ]
    assert shape[0] == shape[1]
