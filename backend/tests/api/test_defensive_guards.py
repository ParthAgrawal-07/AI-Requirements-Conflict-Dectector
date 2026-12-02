"""Defensive not-found guards in the API layer (US-27, ``docs/contracts/permissions.md``).

Every route below resolves its path id through the access layer first, so in normal traffic the
row always exists. Each handler still re-reads it and answers 404 rather than crash if it has
vanished in between (deleted concurrently). These unit tests call the handlers and helpers directly
with a session that finds nothing, and check each one raises ``NotFoundError`` — and that each
scope resolver answers ``None`` (which the access layer turns into a 404) for an unknown id.
"""

import uuid
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from app.api import (
    analytics,
    baselines,
    change_requests,
    channels,
    concerns,
    consequences,
    context,
    decision_rules,
    documents,
    intake,
    issues,
    projects,
    requirements_compose,
    roles,
    social,
    suggestions,
    workspaces,
)
from app.core.errors import NotFoundError
from app.lint import api as lint_api
from app.search import thresholds
from app.services.analytics import Filters

pytestmark = pytest.mark.unit


class _EmptySession:
    """A session in which nothing exists any more."""

    def get(self, _model: type, _id: object) -> None:
        return None

    def scalar(self, _statement: object) -> None:
        return None

    def execute(self, _statement: object) -> Any:
        return SimpleNamespace(first=lambda: None)


DB = _EmptySession()
ID = uuid.uuid4()
CTX = SimpleNamespace(
    user=SimpleNamespace(id=uuid.uuid4()),
    workspace_id=uuid.uuid4(),
    project_id=uuid.uuid4(),
    can=lambda permission, **_: True,
)

# (name, call): each call must raise NotFoundError against the empty session.
GUARDS: list[tuple[str, Callable[[], object]]] = [
    ("projects.get_project", lambda: projects.get_project(ID, CTX, DB)),
    ("projects.update_project", lambda: projects.update_project(ID, None, CTX, DB)),
    ("projects.list_project_members", lambda: projects.list_project_members(ID, CTX, DB)),
    ("projects.set_project_member", lambda: projects.set_project_member(ID, ID, None, CTX, DB)),
    ("workspaces.get_workspace", lambda: workspaces.get_workspace(ID, CTX, DB)),
    ("workspaces.update_workspace", lambda: workspaces.update_workspace(ID, None, CTX, DB)),
    (
        "change_requests.change_request_or_404",
        lambda: change_requests.change_request_or_404(DB, ID),
    ),
    (
        "change_requests.create_change_request",
        lambda: change_requests.create_change_request(ID, None, CTX, DB),
    ),
    ("consequences.get_impact", lambda: consequences.get_impact(ID, CTX, DB)),
    ("issues._issue", lambda: issues._issue(DB, ID)),
    ("issues.create_issue", lambda: issues.create_issue(ID, None, CTX, DB)),
    (
        "documents.upload_document",
        lambda: documents.upload_document(ID, None, CTX, DB, None, None),
    ),
    (
        "documents.get_document without a project scope",
        lambda: documents.get_document(ID, SimpleNamespace(project_id=None), DB),
    ),
    ("context._project", lambda: context._project(DB, ID)),
    ("baselines._baseline", lambda: baselines._baseline(DB, ID)),
    ("baselines.create_baseline", lambda: baselines.create_baseline(ID, None, CTX, DB)),
    ("roles._custom_role", lambda: roles._custom_role(DB, ID)),
    (
        "requirements_compose.propose_requirement",
        lambda: requirements_compose.propose_requirement(ID, None, CTX, DB, None),
    ),
    (
        "intake.RequirementPostRead.build",
        lambda: intake.RequirementPostRead.build(
            DB, SimpleNamespace(message=SimpleNamespace(channel_id=ID))
        ),
    ),
    ("concerns.raise_concern", lambda: concerns.raise_concern(ID, None, CTX, DB)),
    ("channels.create_channel", lambda: channels.create_channel(ID, None, None, CTX, DB)),
    ("analytics.project_analytics", lambda: analytics.project_analytics(ID, CTX, DB, Filters())),
    ("suggestions._finding", lambda: suggestions._finding(DB, ID)),
    ("suggestions._suggestion", lambda: suggestions._suggestion(DB, ID)),
    ("suggestions.get_stats", lambda: suggestions.get_stats(ID, CTX, DB)),
    ("social._requirement", lambda: social._requirement(DB, ID)),
    ("decision_rules._project", lambda: decision_rules._project(DB, ID)),
    ("decision_rules._rule", lambda: decision_rules._rule(DB, ID)),
    ("decision_rules.finding_decision", lambda: decision_rules.finding_decision(ID, CTX, DB)),
    ("decision_rules.issue_decision", lambda: decision_rules.issue_decision(ID, CTX, DB)),
    (
        "decision_rules.change_request_decision",
        lambda: decision_rules.change_request_decision(ID, CTX, DB),
    ),
    ("thresholds._project", lambda: thresholds._project(DB, ID)),
    ("lint._active_project", lambda: lint_api._active_project(DB, ID)),
]


@pytest.mark.parametrize("call", [c for _, c in GUARDS], ids=[n for n, _ in GUARDS])
def test_a_vanished_row_is_a_404_not_a_crash(call: Callable[[], object]) -> None:
    with pytest.raises(NotFoundError):
        call()


RESOLVERS: list[tuple[str, Callable[[Any, uuid.UUID], object]]] = [
    ("decision_rule_id", decision_rules._rule_scope),
    ("suggestion_id", suggestions._suggestion_scope),
    ("change_request_id", change_requests._change_request_scope),
    ("issue_id", issues._issue_scope),
    ("baseline_id", baselines._baseline_scope),
    ("link_id", social._link_scope),
]


@pytest.mark.parametrize("resolver", [r for _, r in RESOLVERS], ids=[n for n, _ in RESOLVERS])
def test_scope_resolvers_answer_none_for_an_unknown_id(
    resolver: Callable[[Any, uuid.UUID], object],
) -> None:
    assert resolver(DB, uuid.uuid4()) is None
