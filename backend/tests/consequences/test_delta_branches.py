"""The findings delta of a change request, branch by branch (Madhav — US-34, US-57, FR-99).

A finding a person raised stays open, a finding the probe found again still holds, an issue the
probe found in the text alone is new, and the label lookups short-cut on nothing to look up.
"""

import uuid
from collections.abc import Callable
from typing import cast

from sqlalchemy.orm import Session

from app.consequences.checks import Outcome, Probe
from app.consequences.delta import _labels, build_delta, open_findings
from app.consequences.impact import Impact
from app.models import CandidatePair, Finding, FindingCategory, Project, Requirement, Severity


def _pair_finding(
    db: Session, project: Project, a: Requirement, b: Requirement, **extra: object
) -> Finding:
    first, second = CandidatePair.ordered(a.id, b.id)
    pair = CandidatePair(requirement_a_id=first, requirement_b_id=second, similarity_score=0.8)
    db.add(pair)
    db.flush()
    finding = Finding(project_id=project.id, candidate_pair_id=pair.id,
                      category=FindingCategory.CONFLICTING, confidence=0.9, rationale="r",
                      original_ai_output={}, **extra)  # fmt: skip
    db.add(finding)
    db.commit()
    return finding


def test_person_findings_stay_open_found_again_still_hold_and_the_text_alone_finds_new(
    db_session: Session, project: Project, make_requirement: Callable[..., Requirement]
) -> None:
    changed = make_requirement("A.", source_req_id="REQ-001")
    raised_with = make_requirement("B.", source_req_id="REQ-002")
    holds_with = make_requirement("C.", source_req_id="REQ-003")
    person = _pair_finding(db_session, project, changed, raised_with, source="person")
    again = _pair_finding(db_session, project, changed, holds_with, severity=Severity.HIGH)
    wording = Finding(project_id=project.id, requirement_id=changed.id,
                      category=FindingCategory.AMBIGUOUS, confidence=0.7, rationale="r",
                      original_ai_output={})  # fmt: skip
    db_session.add(wording)
    db_session.commit()
    probe = Probe(
        pairs=[
            Outcome(raised_with.id, "REQ-002", "done", None),
            Outcome(holds_with.id, "REQ-003", "done", "Conflicting"),
        ],
        single=Outcome(None, None, "done", "Incomplete"),
    )
    impact = Impact(requirement=changed, affected=[], owners=[], stakeholder_groups=[])

    delta = build_delta(db_session, changed, "modify", impact, probe)

    by_id = {e["finding_id"]: e for e in delta["still_open"]}
    assert by_id[str(person.id)]["reason"] == (
        "Raised by a person: only its decision owner closes it"
    )
    assert by_id[str(person.id)]["source"] == "person"
    assert by_id[str(again.id)]["reason"] == "Still holds with the new text"
    assert by_id[str(again.id)]["severity"] == "high"
    assert [(e["finding_id"], e["reason"]) for e in delta["resolved"]] == [
        (str(wording.id), "No longer holds with the new text")
    ]
    assert delta["new"] == [
        {
            "finding_id": None,
            "category": "Incomplete",
            "requirement_ids": [str(changed.id)],
            "labels": ["REQ-001"],
            "source": "ai",
            "reason": "Found by checking the new text on its own",
            "severity": None,
        }
    ]
    assert delta["must_rerun"] == []


def test_lookups_of_nothing_do_not_query() -> None:
    db = cast(Session, None)  # never touched
    assert open_findings(db, []) == []
    assert _labels(db, set()) == {}


def test_open_findings_of_an_unknown_requirement_are_none(db_session: Session) -> None:
    assert open_findings(db_session, [uuid.uuid4()]) == []
