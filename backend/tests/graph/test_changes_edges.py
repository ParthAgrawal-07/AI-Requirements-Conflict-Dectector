"""Change log and time-slider edges (Dhavni — US-50, US-55, FR-95, FR-96).

The log's ``until``/``before`` filters, a Markdown summary with counts but no highlights, a summary
that starts at a date, and the routes' defensive guards (called directly: the scope check refuses
these requests before the handler runs).
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.graph import changelog, changes_api
from app.models import Baseline, GraphState, Project, User
from app.services.access import AccessContext

_NO_CTX = cast(AccessContext, None)


class _FakeDb:
    """Only ``get``: answers from a dict keyed by (model, id)."""

    def __init__(self, rows: dict[tuple[type, Any], object] | None = None) -> None:
        self.rows = rows or {}

    def get(self, model: type, key: Any) -> object | None:
        return self.rows.get((model, key))


def _db(rows: dict[tuple[type, Any], object] | None = None) -> Session:
    return cast(Session, _FakeDb(rows))


def _record(db: Session, project: Project, user: User, sentence: str) -> None:
    changelog.record(
        db,
        project.id,
        revision=None,
        baseline_revision=0,
        actor_id=user.id,
        kind="added",
        sentences=[sentence],
        node_ids=[],
        edge_ids=[],
        counts={},
    )
    db.commit()


def test_the_log_filters_since_until_and_before(
    db_session: Session, project: Project, user: User
) -> None:
    _record(db_session, project, user, "Only.")
    [row] = changelog.events(db_session, project.id)

    assert changelog.events(db_session, project.id, until=row.at)[0].sentence == "Only."
    assert changelog.events(db_session, project.id, until=row.at - timedelta(seconds=1)) == []
    assert changelog.events(db_session, project.id, before=row.at) == []
    assert changelog.events(db_session, project.id, since=row.at)[0].sentence == "Only."
    assert changelog.events(db_session, project.id, since=row.at + timedelta(seconds=1)) == []
    assert changelog.events(db_session, project.id, before=row.at + timedelta(seconds=1))


@pytest.mark.unit
def test_markdown_with_counts_but_no_highlights_has_no_important_section() -> None:
    result = changelog.Summary(
        since=datetime(2027, 1, 3, 10, 0, tzinfo=UTC),
        until=datetime(2027, 1, 4, 10, 0, tzinfo=UTC),
        since_label="3 Jan 2027 10:00",
        counts={"requirements_added": 2},
        highlights=[],
        total_events=2,
    )

    text = changelog.markdown(result)

    assert text == (
        "## Changes since 3 Jan 2027 10:00\n\n"
        "_03 Jan 2027 10:00 UTC – 04 Jan 2027 10:00 UTC_\n\n"
        "- 2 requirements added\n"
    )


@pytest.mark.unit
def test_a_summary_from_a_date_is_labelled_with_that_date() -> None:
    since = datetime(2027, 1, 3, 10, 5, tzinfo=UTC)

    start = changes_api.window(
        _db(), _NO_CTX, uuid.uuid4(), since=since, since_baseline_id=None, since_last_visit=False
    )

    assert start == changes_api.Start(since, "03 Jan 2027 10:05")


@pytest.mark.unit
def test_the_slider_of_a_vanished_project_is_404() -> None:
    with pytest.raises(NotFoundError):
        changes_api.list_revisions(uuid.uuid4(), _NO_CTX, _db())


@pytest.mark.unit
def test_a_snapshot_that_is_missing_or_of_another_project_is_404() -> None:
    project_id = uuid.uuid4()
    other = GraphState(id=uuid.uuid4(), project_id=uuid.uuid4())

    with pytest.raises(NotFoundError):
        changes_api.get_revision(project_id, uuid.uuid4(), _NO_CTX, _db())
    with pytest.raises(NotFoundError):
        changes_api.get_revision(
            project_id, other.id, _NO_CTX, _db({(GraphState, other.id): other})
        )


def _snapshot(project_id: uuid.UUID, baseline_id: uuid.UUID | None) -> GraphState:
    return GraphState(
        id=uuid.uuid4(),
        project_id=project_id,
        graph_revision=5,
        baseline_revision=2,
        baseline_id=baseline_id,
        nodes=[],
        edges=[],
        captured_at=datetime(2027, 1, 3, tzinfo=UTC),
    )


@pytest.mark.unit
def test_a_merge_snapshot_is_named_by_its_baseline_revision() -> None:
    project_id = uuid.uuid4()
    row = _snapshot(project_id, None)

    result = changes_api.get_revision(project_id, row.id, _NO_CTX, _db({(GraphState, row.id): row}))

    assert result.label == "Baseline revision 2"
    assert (result.graph_revision, result.nodes, result.edges) == (5, [], [])


@pytest.mark.unit
def test_a_labelled_snapshot_whose_baseline_is_gone_is_called_baseline() -> None:
    project_id = uuid.uuid4()
    row = _snapshot(project_id, uuid.uuid4())

    result = changes_api.get_revision(project_id, row.id, _NO_CTX, _db({(GraphState, row.id): row}))

    assert result.label == "Baseline"


@pytest.mark.unit
def test_a_labelled_snapshot_is_named_by_its_baseline() -> None:
    project_id = uuid.uuid4()
    baseline = Baseline(id=uuid.uuid4(), project_id=project_id, label="v2.0")
    row = _snapshot(project_id, baseline.id)
    rows: dict[tuple[type, Any], object] = {
        (GraphState, row.id): row,
        (Baseline, baseline.id): baseline,
    }

    assert changes_api.get_revision(project_id, row.id, _NO_CTX, _db(rows)).label == "v2.0"


@pytest.mark.unit
def test_the_preview_of_a_vanished_change_request_is_404() -> None:
    with pytest.raises(NotFoundError):
        changes_api.get_preview(uuid.uuid4(), _NO_CTX, _db())
