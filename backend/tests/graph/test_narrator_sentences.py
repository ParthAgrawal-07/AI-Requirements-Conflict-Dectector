"""Every sentence template of the written feed (Dhavni — US-14, FR-84, US-52, US-53, US-56, FR-87).

White-box: one assertion per branch of ``app.graph.narrator``; requirement text never appears.
"""

import pytest

from app.graph import narrator
from app.graph.narrator import Related

pytestmark = pytest.mark.unit


def test_a_clean_document_analysis_says_analysis_can_miss_conflicts() -> None:
    assert narrator.document_analysed("srs.pdf", []) == (
        "Analysis of srs.pdf finished: no issues detected (analysis can miss conflicts)."
    )


def test_a_single_finding_kind_reads_singular_and_missing_info_reads_once() -> None:
    sentence = narrator.analysed(
        "REQ-1",
        [
            Related("depends_on", "REQ-2"),
            # A pair kind without the other label is skipped for the relation list.
            Related("link", None),
            Related("incomplete", None),
            Related("incomplete", None),
        ],
    )

    assert sentence == "Analysis of REQ-1: 1 dependency on REQ-2 and missing information."


def test_a_review_without_labels_and_a_reclassify_without_new_kind() -> None:
    assert narrator.reviewed("Riya", "escalate", "conflict", []) == "Riya escalated a conflict."
    assert narrator.reviewed(None, "reclassify", "duplicate", ["REQ-1"]) == (
        "Someone reclassified the duplicate on REQ-1."
    )
    assert narrator.reviewed("Riya", "custom", "link", ["REQ-1"]) == (
        "Riya custom the link on REQ-1."
    )


def test_rejected_and_unknown_states() -> None:
    assert narrator.moved("Riya", "REQ-1", "Rejected") == "Riya rejected REQ-1."
    assert narrator.moved("Riya", "REQ-1", "Deprecated") == "Riya moved REQ-1 to Deprecated."
    assert narrator.moved("Riya", "REQ-1", "Archived") == "Riya moved REQ-1 to Archived."
    assert narrator.added(None, "REQ-1", "Under_Review") == "Someone added REQ-1 (Under review)."


def test_removing_an_owner() -> None:
    assert narrator.owner_changed("Riya", "REQ-1", None) == "Riya removed the owner of REQ-1."


def test_issue_sentences() -> None:
    assert narrator.issue_opened("Riya", 3, ["REQ-1", "REQ-2", "REQ-3"]) == (
        "Riya opened ISS-3 on REQ-1, REQ-2 and REQ-3."
    )
    assert narrator.auto_issue_opened(4, ["REQ-1", "REQ-2"], ["Arjun"]) == (
        "ISS-4 opened for the conflict between REQ-1 and REQ-2: assigned to Arjun."
    )
    assert narrator.issue_closed("Riya", 5, "manual") == "Riya closed ISS-5."
    assert narrator.issue_closed(None, 5, "resolved_by_merge") == (
        "ISS-5 closed by a merged change request."
    )
    assert narrator.issue_closed(None, 5, "finding_resolved") == (
        "ISS-5 closed: its finding was resolved."
    )
    assert narrator.issue_closed(None, 5, "other") == "ISS-5 closed."
    assert narrator.issue_reopened("Riya", 6) == "Riya reopened ISS-6."
    assert narrator.issue_reopened("Riya", 6, reflagged=True) == (
        "ISS-6 reopened: its conflict was found again."
    )


def test_change_request_sentences() -> None:
    assert narrator.change_requested("Riya", 7, "REQ-1", "deprecate") == (
        "Riya proposed deprecating REQ-1 (RCR-7)."
    )
    assert narrator.change_requested(None, 8, "REQ-1", "edit") == (
        "Someone proposed a change to REQ-1 (RCR-8)."
    )
    assert narrator.merged("Riya", 7, "REQ-1", 3) == "Riya merged RCR-7: REQ-1 is now v3."


def test_concern_link_and_protection_sentences() -> None:
    assert narrator.concern_raised("Riya", "conflict", ["REQ-1", "REQ-2"]) == (
        "Riya raised a concern: conflict on REQ-1 and REQ-2."
    )
    assert narrator.linked("Riya", "REQ-1", "depends on", "REQ-2") == (
        "Riya linked REQ-1 to REQ-2 (depends on)."
    )
    assert narrator.unlinked(None, "REQ-1", "depends on", "REQ-2") == (
        "Someone removed the link: REQ-1 depends on REQ-2."
    )
    assert narrator.protection_changed("Riya", ["REQ-7", "REQ-9"], True) == (
        "Riya marked REQ-7 and REQ-9 protected (compliance review required)."
    )
    assert narrator.protection_changed("Riya", ["REQ-7"], False) == (
        "Riya removed the protection of REQ-7."
    )
