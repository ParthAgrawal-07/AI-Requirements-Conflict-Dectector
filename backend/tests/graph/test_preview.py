"""The map's Preview layer for a change request (US-50, FR-85, SX-16, SX-17).

White-box: the preview is read from the latest consequence report only, so the report and the
staleness check are replaced and every branch of ``for_change_request`` is driven directly.
"""

import uuid
from dataclasses import dataclass, field
from typing import Any

import pytest

from app.graph import preview as preview_module
from app.graph.preview import GhostEdge, for_change_request
from app.models import Project, Requirement

pytestmark = pytest.mark.unit


@dataclass
class FakeReport:
    status: str = "done"
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    findings_delta: dict[str, Any] | None = None
    affected: list[dict[str, Any]] | None = None


@dataclass
class FakeChangeRequest:
    kind: str = "modify"
    number: int = 7
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    requirement_id: uuid.UUID = field(default_factory=uuid.uuid4)
    project_id: uuid.UUID = field(default_factory=uuid.uuid4)


class FakeSession:
    def __init__(self, *, requirement: bool = True, project: bool = True) -> None:
        self.found = {Requirement: requirement, Project: project}

    def get(self, model: type, _id: uuid.UUID) -> object | None:
        return object() if self.found[model] else None


def _install(
    monkeypatch: pytest.MonkeyPatch, report: FakeReport | None, stale: list[str] | None = None
) -> None:
    monkeypatch.setattr(preview_module, "latest_report", lambda _db, _id: report)
    monkeypatch.setattr(preview_module, "stale_reasons", lambda *_args: list(stale or []))


def _run(cr: FakeChangeRequest, db: FakeSession | None = None) -> preview_module.Preview:
    return for_change_request(db or FakeSession(), cr)  # type: ignore[arg-type]


class TestChecksNotReady:
    @pytest.mark.parametrize(
        ("report", "db"),
        [
            (None, FakeSession()),
            (FakeReport(status="running"), FakeSession()),
            (FakeReport(), FakeSession(requirement=False)),
            (FakeReport(), FakeSession(project=False)),
        ],
        ids=["no-report", "report-running", "requirement-gone", "project-gone"],
    )
    def test_no_picture_until_the_checks_are_done(
        self, monkeypatch: pytest.MonkeyPatch, report: FakeReport | None, db: FakeSession
    ) -> None:
        _install(monkeypatch, report)
        result = _run(FakeChangeRequest(number=12), db)
        assert result.checks_pending is True
        assert result.report_id is None
        assert result.sentences == ["The checks of RCR-12 have not finished: no preview yet."]
        assert result.glowing_edges == [] and result.fading_edge_ids == []

    def test_a_deprecation_removes_its_node_even_before_the_checks(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _install(monkeypatch, None)
        cr = FakeChangeRequest(kind="deprecate")
        assert _run(cr).removed_node_ids == [cr.requirement_id]

    def test_a_modification_removes_nothing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _install(monkeypatch, FakeReport(findings_delta={}))
        assert _run(FakeChangeRequest(kind="modify")).removed_node_ids == []


class TestDelta:
    def test_resolved_and_new_findings_become_fading_and_ghost_edges(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        resolved_id = uuid.uuid4()
        a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        affected = uuid.uuid4()
        report = FakeReport(
            findings_delta={
                "resolved": [
                    {"finding_id": str(resolved_id), "category": "Conflicting"},
                    {"category": "Conflicting"},  # no id: counted, nothing to fade
                ],
                "new": [
                    {
                        "category": "Duplicate",
                        "requirement_ids": [str(a), str(b)],
                        "labels": ["REQ-1", "REQ-2"],
                        "reason": "same wording",
                    },
                    {"category": "Ambiguous", "requirement_ids": [str(c)]},
                ],
            },
            affected=[{"requirement_id": str(affected)}, {"note": "no id"}],
        )
        _install(monkeypatch, report)
        result = _run(FakeChangeRequest(number=3))

        assert result.checks_pending is False
        assert result.report_id == report.id
        assert result.fading_edge_ids == [resolved_id]
        assert result.glowing_edges == [
            GhostEdge(
                source=a,
                target=b,
                kind="duplicate",
                labels=["REQ-1", "REQ-2"],
                reason="same wording",
            ),
            GhostEdge(source=c, target=c, kind="ambiguous", labels=[], reason=""),
        ]
        assert result.affected_node_ids == [affected]
        assert result.sentences == [
            "Merging RCR-3 would resolve 2 conflicts, add 1 possible duplicate and add 1 ambiguity."
        ]

    def test_unknown_categories_and_entries_without_requirements_are_skipped(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        report = FakeReport(
            findings_delta={
                "resolved": [{"category": "Nonsense"}, {}],
                "new": [
                    {"category": "Nonsense", "requirement_ids": [str(uuid.uuid4())]},
                    {"category": "Conflicting", "requirement_ids": []},
                ],
            }
        )
        _install(monkeypatch, report)
        result = _run(FakeChangeRequest(number=5))
        assert result.glowing_edges == []
        assert result.fading_edge_ids == []
        assert result.sentences == ["Merging RCR-5 would not change any finding on the map."]

    def test_a_single_change_is_written_without_a_conjunction(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        report = FakeReport(
            findings_delta={
                "new": [{"category": "Incomplete", "requirement_ids": [str(uuid.uuid4())]}]
            }
        )
        _install(monkeypatch, report)
        assert _run(FakeChangeRequest(number=9)).sentences == [
            "Merging RCR-9 would add 1 missing-information finding."
        ]

    def test_an_empty_report_and_no_affected_list(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _install(monkeypatch, FakeReport(findings_delta=None, affected=None))
        result = _run(FakeChangeRequest(number=1))
        assert result.affected_node_ids == []
        assert result.sentences == ["Merging RCR-1 would not change any finding on the map."]

    def test_plural_dependencies(self, monkeypatch: pytest.MonkeyPatch) -> None:
        ids = [str(uuid.uuid4()), str(uuid.uuid4())]
        new = [{"category": "Dependent", "requirement_ids": ids}] * 2
        _install(monkeypatch, FakeReport(findings_delta={"new": new}))
        assert _run(FakeChangeRequest(number=2)).sentences == [
            "Merging RCR-2 would add 2 dependencies."
        ]


def test_stale_checks_are_named(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(
        monkeypatch, FakeReport(findings_delta={}), stale=["the proposal changed", "new rules"]
    )
    result = _run(FakeChangeRequest(number=4))
    assert result.stale == ["the proposal changed", "new rules"]
    assert result.sentences[-1] == "The checks are out of date: the proposal changed; new rules."
