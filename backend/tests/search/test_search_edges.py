"""Search edges (Heet — US-51, US-53, US-58, FR-83, FR-101, DR-10).

Similar hints for a requirement deleted mid-request, relations where a weaker human link meets a
finding, and the rule checker's value wording, guards, budget fallback and lost insert race.
"""

import logging
import uuid
from collections.abc import Callable
from typing import Any, cast

import pytest
from sqlalchemy import false, select
from sqlalchemy.orm import Session

from app.classification.budget import BudgetExceededError
from app.classification.llm_client import LLMClient
from app.embeddings.contract import SimilarHint
from app.embeddings.model import Embedder
from app.models import (
    AnalysisRun,
    AnalysisRunStatus,
    AnalysisScope,
    CandidatePair,
    Finding,
    FindingCategory,
    Project,
    Requirement,
    RequirementAttribute,
    RequirementLink,
    RequirementState,
)
from app.search import relations, rule_checker, similar
from app.search.rule_checker import RuleChecker, human, incompatible, same_subject


# ── similar hints ───────────────────────────────────────────────────────────────────────────
def test_a_hint_for_a_requirement_deleted_meanwhile_is_dropped(
    db_session: Session,
    project: Project,
    make_requirement: Callable[..., Requirement],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kept = make_requirement("Sessions expire after 30 minutes.", source_req_id="REQ-001")
    gone = uuid.uuid4()
    hints = [SimilarHint(requirement_id=gone, label="REQ-404", similarity=0.99),
             SimilarHint(requirement_id=kept.id, label="REQ-001", similarity=0.91234)]  # fmt: skip
    monkeypatch.setattr(similar, "similar_to_text", lambda *a, **k: hints)

    result = similar.similar_requirements(
        db_session, project.id, "Sessions expire.", cast(Embedder, None)
    )

    assert [(h.requirement_id, h.label, h.similarity) for h in result] == [
        (kept.id, "REQ-001", 0.912)
    ]


# ── relations ───────────────────────────────────────────────────────────────────────────────
@pytest.mark.unit
def test_no_edges_for_no_requirements() -> None:
    db = cast(Session, None)  # never queried
    assert relations.finding_edges(db, []) == []
    assert relations.link_edges(db, []) == []


def test_a_weaker_human_link_does_not_replace_a_conflict(
    db_session: Session,
    project: Project,
    make_requirement: Callable[..., Requirement],
) -> None:
    a = make_requirement("A.", source_req_id="REQ-001", state=RequirementState.APPROVED)
    b = make_requirement("B.", source_req_id="REQ-002", state=RequirementState.APPROVED)
    first, second = CandidatePair.ordered(a.id, b.id)
    pair = CandidatePair(requirement_a_id=first, requirement_b_id=second, similarity_score=0.5)
    db_session.add(pair)
    db_session.flush()
    finding = Finding(project_id=project.id, candidate_pair_id=pair.id,
                      category=FindingCategory.CONFLICTING, confidence=0.9, rationale="r",
                      original_ai_output={})  # fmt: skip
    link = RequirementLink(project_id=project.id, source_id=a.id, target_id=b.id, kind="related_to")
    db_session.add_all([finding, link])
    db_session.commit()

    (only,) = relations.related(db_session, a.id, hops=1)

    assert (only.label, only.kind, only.finding_id, only.link_id) == (
        "REQ-002",
        relations.RelationKind.CONFLICT,
        finding.id,
        None,
    )
    (backward,) = relations.link_edges(db_session, [b.id])
    assert (backward.source, backward.target, backward.kind, backward.link_id) == (
        b.id,
        a.id,
        relations.RelationKind.RELATED,
        link.id,
    )


# ── rule checker: pure helpers ──────────────────────────────────────────────────────────────
@pytest.mark.unit
@pytest.mark.parametrize(
    ("value", "unit", "comparison", "expected"),
    [
        (0.5, "s", "<=", "at most 500 ms"),
        (90.5, "s", "=", "90.5 seconds"),
        (500, "B", None, "500 bytes"),
        (2e6, "B", ">=", "at least 2 MB"),
        (99.9, "%", "=", "99.9%"),
        (64, "chars", "<=", "at most 64 characters"),
        (3, None, "=", "3"),
    ],
)
def test_values_read_in_the_unit_people_use(
    value: float, unit: str | None, comparison: str | None, expected: str
) -> None:
    assert human(value, unit, comparison) == expected


def _attr(**values: Any) -> RequirementAttribute:
    return RequirementAttribute(**values)


@pytest.mark.unit
def test_a_limit_without_a_value_is_never_incompatible() -> None:
    assert incompatible(_attr(value=None), _attr(value=5.0)) is False
    assert incompatible(_attr(value=5.0), _attr(value=None)) is False


@pytest.mark.unit
def test_no_entity_means_no_shared_subject() -> None:
    assert same_subject(_attr(entity=None), _attr(entity="api")) is False
    assert same_subject(_attr(entity="api"), _attr(entity=None)) is False


def _req(body: str, label: str) -> Requirement:
    return Requirement(id=uuid.uuid4(), body=body, source_req_id=label)


@pytest.mark.unit
def test_unbounded_needs_the_same_measure_and_a_shared_subject() -> None:
    finite = _attr(metric="timeout", value=300.0, unit="s", comparison="<=", entity="session")
    open_ = _attr(metric="timeout", value=None, entity="report")
    limit = _req("Each user session shall expire after 5 minutes.", "REQ-001")

    other_measure = _req("Reports are kept indefinitely.", "REQ-002")
    assert rule_checker._unbounded_hits(finite, open_, a_req=limit, b_req=other_measure) == []

    nothing_open = _req("Reports are printed.", "REQ-003")
    assert rule_checker._unbounded_hits(finite, open_, a_req=limit, b_req=nothing_open) == []

    unrelated = _req("Dashboards stay open until the user logs out.", "REQ-004")
    no_nouns = _req("It shall expire after 5 minutes.", "REQ-001")
    assert rule_checker._unbounded_hits(finite, open_, a_req=no_nouns, b_req=unrelated) == []

    (hit,) = rule_checker._unbounded_hits(finite, open_, a_req=limit, b_req=unrelated)
    assert hit.rule_id == "unbounded"
    assert 'REQ-004 sets no limit ("until the user logs out")' in hit.rationale


# ── rule checker: database paths ────────────────────────────────────────────────────────────
class _NoLLM:
    """Stands in for an LLM client; ``extract_with_llm`` is replaced, so it is never called."""


def test_an_exhausted_budget_keeps_the_pattern_reading(
    db_session: Session,
    make_requirement: Callable[..., Requirement],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    requirement = make_requirement("Users like it.")

    def no_budget(*_a: object, **_k: object) -> None:
        raise BudgetExceededError(requirement.project_id)

    monkeypatch.setattr(rule_checker, "extract_with_llm", no_budget)

    with caplog.at_level(logging.INFO, logger=rule_checker.__name__):
        row = rule_checker.index_requirement(db_session, requirement, llm=cast(LLMClient, _NoLLM()))

    assert row.extractor != "llm"
    assert row.requirement_id == requirement.id
    assert "budget exhausted" in caplog.text
    assert "Users like it" not in caplog.text


def test_a_requirement_with_nothing_to_compare_on_has_no_others(
    db_session: Session, make_requirement: Callable[..., Requirement]
) -> None:
    requirement = make_requirement("Statements are kept for 7 years.")
    make_requirement("Statements are deleted after 5 years.")

    empty = RequirementAttribute(entity=None, metric=None, action=None)

    assert RuleChecker(db_session)._others(requirement, empty) == []


def test_a_rejected_requirement_is_not_checked(
    db_session: Session, make_requirement: Callable[..., Requirement]
) -> None:
    rejected = make_requirement("Statements are kept for 7 years.", state=RequirementState.REJECTED)
    make_requirement("Statements are deleted after 5 years.")

    assert RuleChecker(db_session).check(rejected) == []
    assert db_session.scalar(select(RequirementAttribute)) is None


def test_a_finding_another_delivery_stored_first_is_not_stored_twice(
    db_session: Session,
    make_requirement: Callable[..., Requirement],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kept = make_requirement("Statements are kept for 7 years.", source_req_id="REQ-001")
    deleted = make_requirement("Statements are deleted after 5 years.", source_req_id="REQ-002")
    (first,) = RuleChecker(db_session).check_all([kept, deleted])
    # The other delivery's row is not visible to this one's lookup, only to the unique index.
    monkeypatch.setattr(
        rule_checker, "live_rule_finding", lambda *_a: select(Finding.id).where(false())
    )

    assert RuleChecker(db_session).check(kept) == []
    assert [f.id for f in db_session.scalars(select(Finding))] == [first.id]


def test_a_requirement_run_lists_its_requirement_or_nothing(
    db_session: Session, project: Project, make_requirement: Callable[..., Requirement]
) -> None:
    requirement = make_requirement()

    def run(subject: uuid.UUID) -> AnalysisRun:
        return AnalysisRun(project_id=project.id, scope=AnalysisScope.REQUIREMENT,
                           subject_id=subject, status=AnalysisRunStatus.DONE)  # fmt: skip

    assert rule_checker.requirements_of(db_session, run(requirement.id)) == [requirement]
    assert rule_checker.requirements_of(db_session, run(uuid.uuid4())) == []
