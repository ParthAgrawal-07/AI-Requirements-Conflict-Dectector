"""Consequence checks, white-box (Madhav — US-34, FR-64, FR-98, FR-99).

Which requirements are probed, how each probe outcome is recorded (done, failed, over budget,
no model) and how every check turns outcomes into pass / warning / fail / pending / info.
The classifier, context pack and similarity search are replaced, so no database or model runs.
"""

import uuid
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest

from app.classification.budget import BudgetExceededError
from app.classification.classifier import GroupOutcome
from app.classification.llm_client import LLMUnavailableError
from app.consequences import checks
from app.consequences.checks import Check, Outcome, Probe
from app.consequences.impact import Affected, Impact
from app.models import Project, Requirement
from app.search.relations import RelationKind

pytestmark = pytest.mark.unit

PROJECT = uuid.uuid4()


def _req(label: str, *, protected: bool = False, version: int = 2) -> Any:
    return SimpleNamespace(
        id=uuid.uuid4(),
        project_id=PROJECT,
        source_req_id=label,
        body=f"{label} text",
        current_version=version,
        is_protected=protected,
    )


def _affected(
    requirement: Any,
    *,
    depth: int = 1,
    relation: RelationKind = RelationKind.CONFLICT,
    protected: bool = False,
) -> Affected:
    return Affected(
        requirement_id=requirement.id,
        label=requirement.source_req_id,
        depth=depth,
        relation=relation,
        reason="r",
        status="confirmed",
        owner_id=None,
        stakeholder_group=None,
        is_protected=protected,
        finding_id=None,
        path=[],
    )


def _impact(subject: Any, *affected: Affected) -> Impact:
    return Impact(requirement=subject, affected=list(affected), owners=[], stakeholder_groups=[])


def _cr(kind: str = "modify", body: str | None = "New text.", base_version: int = 2) -> Any:
    return SimpleNamespace(
        id=uuid.uuid4(), kind=kind, proposed_body=body, base_version=base_version
    )


class FakeDb:
    def __init__(self, *rows: Any) -> None:
        self.rows = {r.id: r for r in rows}

    def get(self, model: type, ident: uuid.UUID) -> Any:
        if model is Project:
            return SimpleNamespace(id=ident) if ident == PROJECT else None
        assert model is Requirement
        return self.rows.get(ident)


# ── which requirements are probed ───────────────────────────────────────────────────────────
def test_every_direct_target_is_probed_and_hints_only_fill_the_rest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subject = _req("REQ-001")
    direct = [_req(f"REQ-1{i}") for i in range(checks.MAX_PROBES - 1)]
    hint, extra_hint = _req("REQ-201"), _req("REQ-202")
    gone = uuid.uuid4()
    impact = _impact(subject, *(_affected(r) for r in direct), _affected(_req("REQ-999"), depth=2))
    seen: dict[str, Any] = {}

    def similar(
        _db: Any, project_id: uuid.UUID, text: str, _e: Any, *, k: int, exclude: Any
    ) -> Any:
        seen.update(project_id=project_id, text=text, k=k, exclude=exclude)
        ids = [direct[0].id, gone, gone, hint.id, extra_hint.id]
        return [SimpleNamespace(requirement_id=i) for i in ids]

    monkeypatch.setattr(checks, "similar_to_text", similar)
    db = FakeDb(subject, *direct, hint, extra_hint)

    targets = checks._targets(db, subject, "New text.", impact, embedder=object())  # type: ignore[arg-type]

    # One slot is left after the direct targets: the first new hint (unknown here) takes it.
    assert [t.id for t in targets] == [r.id for r in direct]
    assert seen == {
        "project_id": PROJECT,
        "text": "New text.",
        "k": checks.SIMILAR_PROBES,
        "exclude": {subject.id},
    }


def test_without_an_embedder_only_direct_targets_are_probed_never_the_subject() -> None:
    subject, other = _req("REQ-001"), _req("REQ-002")
    impact = _impact(subject, _affected(subject), _affected(other))

    targets = checks._targets(FakeDb(subject, other), subject, "t", impact, None)  # type: ignore[arg-type]

    assert targets == [other]


# ── the probe ───────────────────────────────────────────────────────────────────────────────
def _output(category: str | None, confidence: float = 0.8) -> Any:
    return SimpleNamespace(
        is_issue=category is not None, category=category or "None", confidence=confidence
    )


class FakeClassifier:
    def __init__(self, group: GroupOutcome, single: Any) -> None:
        self.group = group
        self.single = single
        self.calls = 0
        self.seen: list[tuple[str, list[str]]] = []

    def classify_against(
        self, anchor: Any, targets: list[Any], *, pack: Any, project_id: uuid.UUID
    ) -> GroupOutcome:
        self.seen.append((anchor.id, [target.id for target in targets]))
        self.calls += int(bool(targets))
        return self.group

    def classify_single(self, a: Any, *, pack: Any, project_id: uuid.UUID) -> Any:
        if isinstance(self.single, Exception):
            raise self.single
        return self.single


@pytest.fixture
def wire(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    def install(targets: list[Any], classifier: FakeClassifier | None = None) -> None:
        monkeypatch.setattr(checks, "_targets", lambda *_a: targets)
        monkeypatch.setattr(
            checks,
            "ContextPackBuilder",
            lambda _db: SimpleNamespace(build=lambda _p, query_text: "pack"),
        )
        monkeypatch.setattr(checks, "Classifier", lambda _llm: classifier)

    yield install


def test_a_deprecation_probes_nothing(wire: Any) -> None:
    result = checks.probe(FakeDb(), _cr(body=None), _req("REQ-001"), None, object(), None)  # type: ignore[arg-type]

    assert result == Probe()


def test_without_a_model_every_comparison_is_unavailable(wire: Any) -> None:
    a, b = _req("REQ-002"), _req("REQ-003")
    wire([a, b])

    result = checks.probe(FakeDb(), _cr(), _req("REQ-001"), None, None, None)  # type: ignore[arg-type]

    assert [(o.label, o.state) for o in result.pairs] == [
        ("REQ-002", "unavailable"),
        ("REQ-003", "unavailable"),
    ]
    assert result.single == Outcome(None, None, "unavailable") and result.llm_calls == 0


@pytest.mark.parametrize("budget_spent", [False, True], ids=["failed", "budget"])
def test_valid_and_unanswered_group_verdicts_are_each_recorded(
    wire: Any, caplog: pytest.LogCaptureFixture, budget_spent: bool
) -> None:
    targets = [_req("REQ-002"), _req("REQ-003"), _req("REQ-004")]
    group = GroupOutcome(
        results={0: _output("Conflicting", 0.9), 1: _output(None, 0.6)},
        unanswered=[2],
        stopped=BudgetExceededError("spent") if budget_spent else None,
    )
    classifier = FakeClassifier(group, _output("Ambiguous"))
    wire(targets, classifier)

    result = checks.probe(FakeDb(), _cr(), _req("REQ-001"), None, classifier, None)  # type: ignore[arg-type]

    assert [(o.label, o.state, o.category, o.confidence) for o in result.pairs] == [
        ("REQ-002", "done", "Conflicting", 0.9),
        ("REQ-003", "done", None, 0.6),
        ("REQ-004", "budget" if budget_spent else "failed", None, None),
    ]
    assert classifier.seen == [("REQ-001", ["REQ-002", "REQ-003", "REQ-004"])]
    if budget_spent:
        assert result.single == Outcome(None, None, "budget")
        assert result.llm_calls == 1
        assert [o.label for o in result.incomplete] == ["REQ-004", None]
    else:
        assert result.single == Outcome(None, None, "done", "Ambiguous", 0.8)
        assert result.llm_calls == 2
        assert "1 of 3 comparisons failed" in caplog.text
        assert [o.label for o in result.incomplete] == ["REQ-004"]
    assert result.outcome_for(targets[0].id) is result.pairs[0]
    assert result.outcome_for(uuid.uuid4()) is None


@pytest.mark.parametrize(
    ("single", "expected", "calls"),
    [
        (_output("Incomplete", 0.7), Outcome(None, None, "done", "Incomplete", 0.7), 1),
        (_output(None, 0.4), Outcome(None, None, "done", None, 0.4), 1),
        (BudgetExceededError("spent"), Outcome(None, None, "budget"), 0),
        (LLMUnavailableError("503"), Outcome(None, None, "failed"), 1),
    ],
    ids=["issue", "clean", "budget", "failed"],
)
def test_the_wording_probe(wire: Any, single: Any, expected: Outcome, calls: int) -> None:
    classifier = FakeClassifier(GroupOutcome(), single)
    wire([], classifier)

    result = checks.probe(FakeDb(), _cr(), _req("REQ-001"), None, classifier, None)  # type: ignore[arg-type]

    assert result.pairs == [] and result.single == expected and result.llm_calls == calls


# ── the checks ──────────────────────────────────────────────────────────────────────────────
def _by_key(found: list[Check]) -> dict[str, Check]:
    return {c.key: c for c in found}


def _run(
    cr: Any,
    subject: Any,
    impact: Impact,
    result: Probe,
    partners: dict[str, set[uuid.UUID]] | None = None,
) -> dict[str, Check]:
    return _by_key(checks.run_checks(cr, subject, impact, result, open_partners=partners or {}))


def test_a_clean_modification_passes_every_check() -> None:
    subject, other = _req("REQ-001"), _req("REQ-002")
    result = Probe([Outcome(other.id, "REQ-002", "done")], Outcome(None, None, "done"))

    found = _run(_cr(), subject, _impact(subject), result)

    assert {k: c.status for k, c in found.items()} == {
        "stale": "pass",
        "protected": "pass",
        "dependency": "pass",
        "new_conflicts": "pass",
        "duplicates": "pass",
        "wording": "pass",
    }
    assert found["new_conflicts"].message == "None found among 1 related requirement"
    assert found["stale"].message == "Written against REQ-001 v2, its current version"
    assert found["stale"].as_json()["status"] == "pass"


def test_an_outdated_request_on_a_protected_requirement() -> None:
    subject = _req("REQ-001", protected=True, version=3)
    guarded = _req("REQ-002")
    impact = _impact(subject, _affected(guarded, protected=True))

    found = _run(_cr(base_version=2), subject, impact, Probe())

    assert found["stale"].status == "fail"
    assert found["stale"].details == {"base_version": 2, "current_version": 3}
    assert found["protected"].status == "warning"
    assert found["protected"].details == {"labels": ["REQ-001", "REQ-002"]}
    assert found["new_conflicts"].message == "None found among 0 related requirements"


def test_affecting_a_protected_requirement_asks_for_review() -> None:
    subject = _req("REQ-001")
    impact = _impact(subject, _affected(_req("REQ-009"), depth=2, protected=True))

    check = _run(_cr(), subject, impact, Probe())["protected"]

    assert check.status == "warning" and check.message.startswith("Affects protected REQ-009")


@pytest.mark.parametrize(
    ("kind", "count", "status", "verb"),
    [("deprecate", 1, "fail", "depends"), ("modify", 2, "warning", "depend")],
)
def test_dependants_fail_a_deprecation_and_warn_a_modification(
    kind: str, count: int, status: str, verb: str
) -> None:
    subject = _req("REQ-001")
    dependants = [_req(f"REQ-01{i}") for i in range(count)]
    impact = _impact(
        subject,
        *(_affected(d, relation=RelationKind.REQUIRED_BY) for d in dependants),
        _affected(_req("REQ-050"), relation=RelationKind.DEPENDS_ON),
    )

    check = _run(_cr(kind=kind), subject, impact, Probe())["dependency"]

    labels = [d.source_req_id for d in dependants]
    assert check.status == status and check.details == {"labels": labels}
    assert check.message.startswith(f"{', '.join(labels)} {verb} on REQ-001")


def test_a_deprecation_has_no_text_to_check() -> None:
    subject = _req("REQ-001")

    found = _run(_cr(kind="deprecate", body=None), subject, _impact(subject), Probe())

    for key in ("new_conflicts", "duplicates", "wording"):
        assert (found[key].status, found[key].message) == (
            "info",
            "A deprecation writes no new text",
        )


def test_new_conflicts_and_duplicates_name_only_requirements_without_an_open_finding() -> None:
    subject = _req("REQ-001")
    known, new, dup = _req("REQ-002"), _req("REQ-003"), _req("REQ-004")
    result = Probe(
        [
            Outcome(known.id, "REQ-002", "done", "Conflicting"),
            Outcome(new.id, "REQ-003", "done", "Conflicting"),
            Outcome(dup.id, None, "done", "Duplicate"),
        ],
        Outcome(None, None, "done", "Ambiguous"),
    )

    found = _run(_cr(), subject, _impact(subject), result, {"Conflicting": {known.id}})

    assert found["new_conflicts"].status == "fail"
    assert found["new_conflicts"].message == "The new text conflicts with REQ-003"
    assert found["new_conflicts"].details == {
        "requirement_ids": [str(new.id)],
        "labels": ["REQ-003"],
    }
    assert found["duplicates"].status == "warning"
    assert found["duplicates"].message == "The new text may duplicate ?"
    assert found["wording"].status == "warning"
    assert found["wording"].message == "The new text looks ambiguous"
    assert found["wording"].details == {"category": "Ambiguous"}


@pytest.mark.parametrize(
    ("states", "status", "message"),
    [
        (["failed", "budget"], "pending", "Waiting for analysis budget"),
        (["failed", "unavailable"], "info", "No analysis model is configured"),
        (["done", "failed"], "info", "could not answer for some requirements"),
    ],
)
def test_comparisons_that_did_not_run_are_never_reported_as_passing(
    states: list[str], status: str, message: str
) -> None:
    subject = _req("REQ-001")
    outcomes = [Outcome(uuid.uuid4(), f"REQ-1{i}", s) for i, s in enumerate(states)]  # type: ignore[arg-type]
    result = Probe(outcomes, Outcome(None, None, "done", "Incomplete"))

    found = _run(_cr(), subject, _impact(subject), result)

    check = found["new_conflicts"]
    assert check.status == status and message in check.message
    assert check.details == {"labels": [o.label for o in outcomes if o.state != "done"]}
    assert found["wording"].message == "The new text looks incomplete"


@pytest.mark.parametrize(
    ("single", "status", "message"),
    [
        (None, "info", "could not answer"),
        (Outcome(None, None, "budget"), "pending", "Waiting for analysis budget"),
        (Outcome(None, None, "unavailable"), "info", "No analysis model"),
    ],
)
def test_a_wording_probe_that_did_not_run(
    single: Outcome | None, status: str, message: str
) -> None:
    subject = _req("REQ-001")

    check = _run(_cr(), subject, _impact(subject), Probe([], single))["wording"]

    assert check.status == status and message in check.message
