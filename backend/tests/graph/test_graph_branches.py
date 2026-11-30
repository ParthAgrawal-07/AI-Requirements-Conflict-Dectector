"""Map edges (Dhavni — US-14, US-50, US-53, US-55, FR-84, FR-85): deltas for an unknown project,
human links, resolved conflicts and failing side effects; run deltas with skipped findings;
placement, snapshots for the time slider, and marking the change log seen."""

import logging
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.graph import changelog, deltas, positions, revisions
from app.graph import service as graph_service
from app.models import (
    AnalysisRun,
    AnalysisRunStatus,
    AnalysisScope,
    Baseline,
    ChangeLogVisit,
    Finding,
    FindingCategory,
    FindingStatus,
    GraphState,
    NodePosition,
    Project,
    Requirement,
    RequirementLink,
    User,
    Workspace,
)
from app.realtime import bus
from tests.analysis_helpers import make_post
from tests.api.conftest import headers_for
from tests.graph.test_deltas import pair_finding


@pytest.fixture
def events(monkeypatch: pytest.MonkeyPatch) -> Iterator[bus.InProcessEventBus]:
    test_bus = bus.InProcessEventBus()
    monkeypatch.setattr(bus, "get_bus", lambda: test_bus)
    yield test_bus


def _run(db: Session, project: Project, scope: AnalysisScope, subject_id: uuid.UUID) -> AnalysisRun:
    run = AnalysisRun(
        project_id=project.id, scope=scope, subject_id=subject_id, status=AnalysisRunStatus.DONE
    )
    db.add(run)
    db.commit()
    return run


def _single(db: Session, requirement: Requirement, run: AnalysisRun, **extra: Any) -> Finding:
    finding = Finding(
        project_id=requirement.project_id,
        requirement_id=requirement.id,
        analysis_run_id=run.id,
        category=extra.pop("category", FindingCategory.AMBIGUOUS),
        confidence=0.7,
        rationale="r",
        original_ai_output={},
        **extra,
    )
    db.add(finding)
    db.commit()
    return finding


# ── publish ─────────────────────────────────────────────────────────────────────────────────
def test_a_delta_for_an_unknown_project_is_not_published(
    db_session: Session, events: bus.InProcessEventBus
) -> None:
    change = deltas.Change(requirements={uuid.uuid4()}, sentences=["x"])

    assert deltas.publish(db_session, uuid.uuid4(), change) is None
    assert events.published == []


def test_new_human_links_are_added_and_removed_ones_listed(
    db_session: Session, project: Project, user: User, events: bus.InProcessEventBus
) -> None:
    a = make_post(db_session, project, user, "a", label="REQ-001")
    b = make_post(db_session, project, user, "b", label="REQ-002")
    link = RequirementLink(project_id=project.id, source_id=a.id, target_id=b.id, kind="refines")
    db_session.add(link)
    db_session.commit()
    gone = uuid.uuid4()

    delta = deltas.publish(
        db_session, project.id, deltas.Change(new_links={link.id}, removed_links={gone})
    )

    assert delta is not None
    (edge,) = delta.added.edges
    assert (edge.id, edge.kind, edge.link_kind, edge.found_by) == (
        link.id,
        "link",
        "refines",
        "person",
    )
    assert delta.removed.edge_ids == [gone]


def test_a_resolved_conflict_is_counted_in_the_change_log(
    db_session: Session,
    project: Project,
    user: User,
    events: bus.InProcessEventBus,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    a = make_post(db_session, project, user, "a", label="REQ-001")
    b = make_post(db_session, project, user, "b", label="REQ-002")
    resolved = pair_finding(db_session, a, b, status=FindingStatus.DISMISSED)
    recorded: list[dict[str, Any]] = []
    monkeypatch.setattr(changelog, "record", lambda _db, _p, **kwargs: recorded.append(kwargs))

    delta = deltas.publish(
        db_session,
        project.id,
        deltas.Change(findings={resolved.id}, sentences=["REQ-001 conflict resolved."]),
    )

    assert delta is not None and delta.removed.edge_ids == [resolved.id]
    (row,) = recorded
    assert row["counts"] == {"conflicts_resolved": 1}
    assert row["kind"] == "changed" and row["node_ids"] == {a.id, b.id}


def test_a_failing_change_log_never_stops_the_delta(
    db_session: Session,
    project: Project,
    user: User,
    events: bus.InProcessEventBus,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    post = make_post(db_session, project, user, "a", label="REQ-001")

    def broken(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("log table locked")

    monkeypatch.setattr(changelog, "record", broken)

    with caplog.at_level(logging.ERROR):
        delta = deltas.publish(
            db_session, project.id, deltas.Change(new_requirements={post.id}, sentences=["Added."])
        )

    assert delta is not None and [n.id for n in delta.added.nodes] == [post.id]
    assert f"Change log rows for project {project.id} revision 1 failed" in caplog.text
    assert len(events.published) == 1


def test_a_failing_snapshot_never_stops_the_delta(
    db_session: Session,
    project: Project,
    user: User,
    events: bus.InProcessEventBus,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    post = make_post(db_session, project, user, "a", label="REQ-001")

    def broken(_db: Session, _project_id: uuid.UUID) -> bool:
        raise RuntimeError("snapshot failed")

    monkeypatch.setattr(revisions, "capture_revision", broken)

    with caplog.at_level(logging.ERROR):
        delta = deltas.publish(db_session, project.id, deltas.Change(requirements={post.id}))

    assert delta is not None
    assert f"Map snapshot for project {project.id} failed" in caplog.text
    assert len(events.published) == 1


# ── run deltas ──────────────────────────────────────────────────────────────────────────────
def test_a_change_request_run_has_no_map_delta(
    db_session: Session, project: Project, events: bus.InProcessEventBus
) -> None:
    run = _run(db_session, project, AnalysisScope.CHANGE_REQUEST, uuid.uuid4())

    assert deltas.run_finished(db_session, run) is None
    assert events.published == []


def test_a_document_run_for_a_document_that_is_gone_publishes_nothing(
    db_session: Session, project: Project, events: bus.InProcessEventBus
) -> None:
    run = _run(db_session, project, AnalysisScope.DOCUMENT, uuid.uuid4())

    assert deltas.run_finished(db_session, run) is None
    assert events.published == []


def test_a_requirement_run_skips_hidden_and_undrawable_findings(
    db_session: Session,
    project: Project,
    user: User,
    events: bus.InProcessEventBus,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    post = make_post(db_session, project, user, "Pages load fast.", label="REQ-031")
    run = _run(db_session, project, AnalysisScope.REQUIREMENT, post.id)
    dismissed = _single(db_session, post, run, status=FindingStatus.DISMISSED)
    undrawable = _single(db_session, post, run, category=FindingCategory.INCOMPLETE)
    vague = _single(db_session, post, run)
    real_edge_of = graph_service.edge_of
    monkeypatch.setattr(
        graph_service,
        "edge_of",
        lambda finding, pair: None if finding.id == undrawable.id else real_edge_of(finding, pair),
    )

    delta = deltas.run_finished(db_session, run)

    assert delta is not None
    assert delta.sentences == ["Analysis of REQ-031: ambiguous wording."]
    added = {e.id for e in delta.added.edges}
    assert vague.id in added and dismissed.id not in added
    assert {n.id for n in delta.changed.nodes} == {post.id}


def test_an_unfinished_requirement_run_says_why(
    db_session: Session, project: Project, user: User, events: bus.InProcessEventBus
) -> None:
    post = make_post(db_session, project, user, "Pages load fast.", label="REQ-031")
    run = _run(db_session, project, AnalysisScope.REQUIREMENT, post.id)
    run.error_message = "budget exhausted"
    db_session.commit()

    delta = deltas.run_finished(db_session, run)

    assert delta is not None
    assert delta.sentences == ["Analysis of REQ-031 did not finish: budget exhausted"]


# ── graph service ───────────────────────────────────────────────────────────────────────────
def test_stale_and_merged_findings_are_off_the_map() -> None:
    stale = Finding(is_stale=True, status=FindingStatus.FLAGGED)
    merged = Finding(is_stale=False, status=FindingStatus.MERGED)
    dismissed = Finding(is_stale=False, status=FindingStatus.DISMISSED)

    assert graph_service.on_the_map(stale, include_dismissed=True) is False
    assert graph_service.on_the_map(merged, include_dismissed=True) is False
    assert graph_service.on_the_map(dismissed, include_dismissed=True) is True


def test_link_edges_can_be_read_by_id(db_session: Session, project: Project, user: User) -> None:
    a = make_post(db_session, project, user, "a", label="REQ-001")
    b = make_post(db_session, project, user, "b", label="REQ-002")
    wanted = RequirementLink(project_id=project.id, source_id=a.id, target_id=b.id, kind="refines")
    other = RequirementLink(
        project_id=project.id, source_id=b.id, target_id=a.id, kind="related_to"
    )
    db_session.add_all([wanted, other])
    db_session.commit()

    assert [e.id for e in graph_service.link_edges(db_session, project.id, {wanted.id})] == [
        wanted.id
    ]
    assert len(graph_service.link_edges(db_session, project.id)) == 2


def test_a_row_that_cannot_be_drawn_is_left_out_of_the_edges(
    db_session: Session,
    project: Project,
    user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    a = make_post(db_session, project, user, "a", label="REQ-001")
    b = make_post(db_session, project, user, "b", label="REQ-002")
    c = make_post(db_session, project, user, "c", label="REQ-003")
    kept = pair_finding(db_session, a, b)
    dropped = pair_finding(db_session, b, c, category=FindingCategory.DUPLICATE)
    real_edge = graph_service._edge
    monkeypatch.setattr(
        graph_service,
        "_edge",
        lambda finding_id, *rest: (
            None if finding_id == dropped.id else real_edge(finding_id, *rest)
        ),
    )

    assert [e.id for e in graph_service.edges(db_session, project.id)] == [kept.id]


# ── positions ───────────────────────────────────────────────────────────────────────────────
def test_placing_nothing_places_nothing(db_session: Session, project: Project) -> None:
    assert positions.place_near_neighbours(db_session, project.id, {}) == set()


def test_a_node_that_already_has_a_position_is_not_moved(
    db_session: Session, project: Project, user: User
) -> None:
    a = make_post(db_session, project, user, "a", label="REQ-001")
    b = make_post(db_session, project, user, "b", label="REQ-002")
    db_session.add_all(
        [
            NodePosition(requirement_id=a.id, project_id=project.id, x=1, y=2),
            NodePosition(requirement_id=b.id, project_id=project.id, x=300, y=300),
        ]
    )
    db_session.commit()

    assert positions.place_near_neighbours(db_session, project.id, {a.id: [b.id]}) == set()
    assert positions.positioned(db_session, [a.id, b.id, uuid.uuid4()]) == {a.id, b.id}
    position = db_session.get(NodePosition, a.id)
    assert position is not None and (position.x, position.y) == (1, 2)


# ── revisions (the time slider) ─────────────────────────────────────────────────────────────
def test_no_snapshot_for_an_unknown_project_or_before_the_first_merge(
    db_session: Session, project: Project
) -> None:
    assert revisions.capture_revision(db_session, uuid.uuid4()) is False
    assert revisions.capture_revision(db_session, project.id) is False  # baseline revision 0
    assert db_session.scalar(select(GraphState)) is None


def test_each_baseline_revision_is_frozen_once_and_listed_with_baselines(
    db_session: Session,
    project: Project,
    user: User,
) -> None:
    a = make_post(db_session, project, user, "a", label="REQ-001")
    b = make_post(db_session, project, user, "b", label="REQ-002")
    pair_finding(db_session, a, b)
    project.baseline_revision = 1
    project.graph_revision = 4
    db_session.commit()

    assert revisions.capture_revision(db_session, project.id) is True
    assert revisions.capture_revision(db_session, project.id) is False
    baseline = Baseline(
        project_id=project.id, label="v1.0 sign-off", baseline_revision=1, requirement_count=2
    )
    db_session.add(baseline)
    db_session.flush()
    frozen = revisions.capture_baseline(db_session, project, baseline)
    db_session.commit()

    points = revisions.points(db_session, project)

    assert [(p.label, p.kind, p.nodes, p.edges) for p in points] == [
        ("Baseline revision 1", "baseline_revision", 2, 1),
        ("v1.0 sign-off", "baseline", 2, 1),
        ("Now", "now", 0, 0),
    ]
    assert points[1].id == frozen.id and points[1].baseline_id == baseline.id
    assert (points[0].graph_revision, points[-1].graph_revision) == (4, 4)
    assert points[-1].id is None and points[-1].at is None
    nodes, edges = revisions.state(frozen)
    assert {n.id for n in nodes} == {a.id, b.id} and edges[0].kind == "conflict"


# ── PUT /projects/{p}/changes/seen ──────────────────────────────────────────────────────────
def test_marking_changes_seen_records_the_visit(
    client: TestClient, db_session: Session, project: Project, user: User
) -> None:
    url = f"/api/v1/projects/{project.id}/changes/seen"
    first = client.put(url, headers=headers_for(user))

    assert first.status_code == 200
    assert first.json()["previous"] is None
    assert db_session.get(ChangeLogVisit, (user.id, project.id)) is not None

    second = client.put(url, headers=headers_for(user))
    assert second.status_code == 200
    assert second.json()["previous"] is not None
    assert second.json()["previous"] <= second.json()["seen_at"]


def test_marking_changes_seen_is_404_for_unknown_projects_and_non_members(
    client: TestClient,
    db_session: Session,
    user: User,
    make_workspace: Callable[..., Workspace],
    make_project: Callable[..., Project],
) -> None:
    foreign = make_project(workspace=make_workspace())

    for project_id in (uuid.uuid4(), foreign.id):
        response = client.put(
            f"/api/v1/projects/{project_id}/changes/seen", headers=headers_for(user)
        )
        assert response.status_code == 404
    assert db_session.scalar(select(ChangeLogVisit)) is None
