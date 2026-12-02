"""Classifying a group of candidate pairs in one call (Keval — NFR-28, US-05, US-31, G1): each pair
ends exactly as it would one at a time — done with or without a finding, failed, or pending —
and a stored direction always reads in the pair's own order."""

import json
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.classification.budget import BudgetExceededError, CountingBudget
from app.classification.llm_client import (
    FakeTransport,
    LLMClient,
    LLMError,
    LLMRefusedError,
    LLMUnavailableError,
)
from app.classification.prompting import GROUP_PROMPT_LABEL, PROMPT_VERSION
from app.classification.tasks import classify_candidate_pair, classify_pair_group
from app.core.errors import AppError
from app.models import (
    CandidatePair,
    ClassificationStatus,
    Finding,
    FindingCategory,
    Project,
    ProjectStatus,
    Requirement,
)


def verdict(label: str, category: str = "None", direction: str | None = None) -> dict[str, Any]:
    return {
        "id": label,
        "category": category,
        "confidence": 0.9,
        "rationale": f"REQ-031 and {label} were compared.",
        "dependency_direction": direction,
        "evidence": [],
    }


def reply(*verdicts: dict[str, Any]) -> str:
    return json.dumps({"results": list(verdicts)})


class Star:
    """A posted requirement (the anchor) and its three neighbours, one candidate pair each."""

    def __init__(self, db: Session, make_requirement: Callable[..., Requirement]) -> None:
        self.db = db
        self.anchor = make_requirement("Sessions end after 30 minutes.", source_req_id="REQ-031")
        self.others = [
            make_requirement("Sessions end after 5 minutes.", source_req_id="REQ-014"),
            make_requirement("Sessions are logged.", source_req_id="REQ-020"),
            make_requirement("Session renewal needs an active session.", source_req_id="REQ-040"),
        ]
        self.pairs: list[CandidatePair] = []
        for other in self.others:
            a_id, b_id = CandidatePair.ordered(self.anchor.id, other.id)
            pair = CandidatePair(requirement_a_id=a_id, requirement_b_id=b_id, similarity_score=0.8)
            db.add(pair)
            self.pairs.append(pair)
        db.commit()

    @property
    def pair_ids(self) -> list[uuid.UUID]:
        return [pair.id for pair in self.pairs]

    def run(self, llm: LLMClient) -> list[Finding]:
        return classify_pair_group(self.db, self.anchor.id, self.pair_ids, llm)

    def status(self) -> list[tuple[ClassificationStatus, str | None]]:
        for pair in self.pairs:
            self.db.refresh(pair)
        return [(pair.classification_status, pair.last_error) for pair in self.pairs]


@pytest.fixture
def star(db_session: Session, make_requirement: Callable[..., Requirement]) -> Star:
    return Star(db_session, make_requirement)


DONE = (ClassificationStatus.DONE, None)


def test_three_pairs_cost_one_call_and_each_gets_its_finding(
    star: Star, db_session: Session
) -> None:
    transport = FakeTransport(
        [reply(verdict("REQ-014", "Conflicting"), verdict("REQ-020"), verdict("REQ-040"))]
    )

    findings = star.run(LLMClient(transport))

    assert len(transport.calls) == 1
    assert star.status() == [DONE, DONE, DONE]
    (finding,) = findings
    assert finding.category is FindingCategory.CONFLICTING
    assert finding.candidate_pair_id == star.pairs[0].id
    assert finding.prompt_version == GROUP_PROMPT_LABEL
    assert finding.original_ai_output["focus_requirement"] == "REQ-031"
    assert db_session.scalars(select(Finding)).all() == [finding]


def test_a_stored_direction_reads_in_the_pairs_own_order(star: Star) -> None:
    # The model says the focus requirement (REQ-031) depends on REQ-040.
    llm = LLMClient(
        FakeTransport(
            [
                reply(
                    verdict("REQ-014"),
                    verdict("REQ-020"),
                    verdict("REQ-040", "Dependent", "A_depends_on_B"),
                )
            ]
        )
    )

    (finding,) = star.run(llm)

    pair = star.pairs[2]
    anchor_is_a = pair.requirement_a_id == star.anchor.id
    expected = "A_depends_on_B" if anchor_is_a else "B_depends_on_A"
    assert finding.original_ai_output["dependency_direction"] == expected


def test_pairs_already_classified_are_not_asked_again(star: Star) -> None:
    star.run(
        LLMClient(FakeTransport([reply(*(verdict(o.source_req_id or "") for o in star.others))]))
    )
    again = FakeTransport([])

    assert star.run(LLMClient(again)) == []
    assert again.calls == []


def test_only_the_pending_pairs_of_a_group_are_asked(star: Star) -> None:
    first = star.pairs[0]
    first.classification_status = ClassificationStatus.DONE
    first.a_version = first.b_version = 1
    star.db.commit()
    transport = FakeTransport([reply(verdict("REQ-020"), verdict("REQ-040"))])

    star.run(LLMClient(transport))

    user = transport.calls[0][1]
    assert 'id="REQ-014"' not in user and 'id="REQ-020"' in user and 'id="REQ-040"' in user


def test_a_group_of_one_is_stored_as_a_pair(star: Star) -> None:
    pair_reply = {k: v for k, v in verdict("REQ-014", "Conflicting").items() if k != "id"}
    llm = LLMClient(FakeTransport([json.dumps(pair_reply)]))

    (finding,) = classify_pair_group(star.db, star.anchor.id, star.pair_ids[:1], llm)

    assert finding.prompt_version == PROMPT_VERSION
    assert "focus_requirement" not in finding.original_ai_output


def test_a_verdict_still_invalid_after_the_re_asks_fails_only_its_pair(star: Star) -> None:
    replies = [reply(verdict("REQ-014"), verdict("REQ-020"))] + [reply()] * 3

    star.run(LLMClient(FakeTransport(replies)))

    assert star.status() == [DONE, DONE, (ClassificationStatus.FAILED, "invalid_output")]


def test_over_budget_mid_group_keeps_the_answers_and_leaves_the_rest_pending(star: Star) -> None:
    llm = LLMClient(FakeTransport([reply(verdict("REQ-014", "Conflicting"))]), CountingBudget(1))

    with pytest.raises(BudgetExceededError):
        star.run(llm)

    pending = (ClassificationStatus.PENDING, "budget_exhausted")
    assert star.status() == [DONE, pending, pending]
    assert star.db.scalars(select(Finding)).one().candidate_pair_id == star.pairs[0].id


def test_over_budget_before_the_call_leaves_every_pair_pending(star: Star) -> None:
    with pytest.raises(BudgetExceededError):
        star.run(LLMClient(FakeTransport([]), CountingBudget(0)))

    assert star.status() == [(ClassificationStatus.PENDING, "budget_exhausted")] * 3


def test_a_provider_outage_mid_group_keeps_the_answers_for_the_retry(star: Star) -> None:
    llm = LLMClient(FakeTransport([reply(verdict("REQ-014"))]))  # then: no more replies

    with pytest.raises(LLMUnavailableError):
        star.run(llm)

    assert star.status() == [
        DONE,
        (ClassificationStatus.PENDING, None),
        (ClassificationStatus.PENDING, None),
    ]
    retry = FakeTransport([reply(verdict("REQ-020"), verdict("REQ-040"))])
    star.run(LLMClient(retry))
    assert len(retry.calls) == 1 and star.status() == [DONE, DONE, DONE]


def test_a_refusal_fails_every_pair_of_the_group(star: Star) -> None:
    class Refusing:
        label = "fake/refusing"

        def send(self, system: str, user: str) -> str:
            raise LLMRefusedError("declined")

    assert star.run(LLMClient(Refusing())) == []
    assert star.status() == [(ClassificationStatus.FAILED, "refused")] * 3


def test_a_project_in_setup_is_refused_before_any_call(star: Star, project: Project) -> None:
    project.status = ProjectStatus.SETUP
    star.db.commit()
    transport = FakeTransport([])

    with pytest.raises(AppError):
        star.run(LLMClient(transport))
    assert transport.calls == []


class Rejecting:
    """The provider turns the request down (Groq answers 400 when JSON mode fails)."""

    label = "fake/rejecting"

    def send(self, system: str, user: str) -> str:
        raise LLMError("Groq rejected the request as invalid")


def test_a_rejected_request_fails_the_group_visibly_instead_of_crashing(star: Star) -> None:
    assert star.run(LLMClient(Rejecting())) == []

    assert star.status() == [(ClassificationStatus.FAILED, "llm_error")] * 3


def test_a_rejected_re_ask_keeps_the_answers_and_fails_the_rest(star: Star) -> None:
    class AnswerThenReject:
        label = "fake/half"

        def __init__(self) -> None:
            self.calls = 0

        def send(self, system: str, user: str) -> str:
            self.calls += 1
            if self.calls == 1:
                return reply(verdict("REQ-014"))
            raise LLMError("Groq rejected the request as invalid")

    star.run(LLMClient(AnswerThenReject()))

    failed = (ClassificationStatus.FAILED, "llm_error")
    assert star.status() == [DONE, failed, failed]


def test_a_rejected_request_fails_a_single_pair_visibly(star: Star) -> None:
    assert classify_candidate_pair(star.db, star.pairs[0].id, LLMClient(Rejecting())) is None

    assert star.status()[0] == (ClassificationStatus.FAILED, "llm_error")
