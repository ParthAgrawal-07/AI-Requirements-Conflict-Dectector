"""Edge cases of the pure classification helpers (Keval — US-05, US-07, US-45, US-51, US-58;
FR-13, FR-14, FR-68, FR-93, FR-101, DR-07): explanation spans, attribute patterns, prompt
loading, and the suggestion and wording guards when the model fails or keeps breaking rules."""

import json
import uuid

import pytest

from app.classification.attributes import AttributeExtractor, _number, _phrase
from app.classification.context_pack import ContextPack
from app.classification.explain import Subject, explain_pair, locate
from app.classification.llm_client import FakeTransport, LLMClient
from app.classification.prompting import category_guidance, pattern_matches
from app.classification.schemas import PairClassificationOutput, RequirementInput
from app.classification.suggest import Example, build_messages, guidance, propose
from app.classification.wording import build_messages as wording_messages
from app.classification.wording import improve

pytestmark = pytest.mark.unit

EMPTY = ContextPack(context_version=None, text="")
A = Subject(id=uuid.uuid4(), label="REQ-001", text="Sessions shall time out after 30 minutes.")
B = Subject(id=uuid.uuid4(), label="REQ-002", text="Payments shall use the bank gateway.")
PAIR = [
    RequirementInput(id="REQ-012", text="Sessions shall time out after 30 minutes."),
    RequirementInput(id="REQ-031", text="Payment screens shall time out after 5 minutes."),
]


# ── explain ─────────────────────────────────────────────────────────────────────────────────
def test_a_quote_shorter_than_two_characters_is_not_located() -> None:
    assert locate("'x'", [A, B]) is None
    assert locate('""', [A]) is None


def test_a_quote_is_looked_for_in_the_next_requirement_when_the_first_lacks_it() -> None:
    span = locate("BANK   gateway", [A, B])

    assert span is not None
    assert (span["label"], span["quote"]) == ("REQ-002", "bank gateway")
    assert B.text[span["start"] : span["end"]] == "bank gateway"


def test_b_depending_on_a_is_explained_and_repeated_quotes_give_one_span() -> None:
    output = PairClassificationOutput(
        category="Dependent",
        confidence=0.8,
        rationale="Payments need a session.",
        dependency_direction="B_depends_on_A",
        evidence=["time out", "Time Out", "not in either text"],
    )

    explanation = explain_pair(output, A, B)

    assert explanation.text == "Payments need a session. REQ-002 depends on REQ-001."
    assert [s["quote"] for s in explanation.evidence_spans] == ["time out"]


# ── attributes ──────────────────────────────────────────────────────────────────────────────
def test_a_plural_in_ies_becomes_singular() -> None:
    assert _phrase("the access policies") == "access policy"


def test_a_bare_number_is_skipped_for_the_next_one_with_context() -> None:
    # "3" has no unit and no comparison word; "for 30 days" does.
    assert _number("keep 3 copies for 30 days") == (30 * 86_400, "s", "=", "time")


def test_a_counted_noun_gives_a_count_metric() -> None:
    attributes = AttributeExtractor().extract("The account shall lock after 5 attempts.")

    assert (attributes.value, attributes.unit) == (5.0, "count")
    assert attributes.metric == "lockout:attempt"


def test_not_after_a_plain_modal_negates_it() -> None:
    attributes = AttributeExtractor().extract("The report is not editable after approval.")

    assert attributes.negated is True
    assert attributes.modality == "shall_not"
    assert attributes.action == "editabl"


# ── prompting ───────────────────────────────────────────────────────────────────────────────
def test_a_missing_category_prompt_is_a_clear_error() -> None:
    with pytest.raises(FileNotFoundError, match="no-such-category"):
        category_guidance(("no-such-category",))


def test_a_vague_term_used_twice_is_reported_once() -> None:
    matches = pattern_matches("The page shall be fast, really fast.")

    assert [term.lower() for term, _ in matches].count("fast") == 1


# ── suggest ─────────────────────────────────────────────────────────────────────────────────
def test_an_unknown_category_has_no_guidance() -> None:
    with pytest.raises(KeyError, match="Nonsense"):
        guidance("Nonsense")


def test_examples_from_other_categories_leave_no_examples_block() -> None:
    _, user = build_messages(
        "Conflicting",
        PAIR,
        "Different timeouts.",
        pack=EMPTY,
        examples=[Example(category="Duplicate", outcome="accepted", text="Merged text.")],
    )

    assert "<examples>" not in user
    assert "Merged text." not in user


def test_an_unavailable_model_gives_no_suggestions_and_counts_the_call() -> None:
    output, calls = propose(
        "Conflicting", PAIR, "x", llm=LLMClient(FakeTransport([])), pack=EMPTY, project_id=None
    )

    assert (output, calls) == (None, 1)


def test_two_rejected_replies_give_no_suggestions() -> None:
    bad = json.dumps(
        {
            "options": [
                {
                    "text": "Sessions shall time out after 99 minutes.",
                    "target": "REQ-012",
                    "trade_off": "Longer sessions.",
                    "confidence": 0.5,
                    "tbd_slots": [],
                }
            ]
        }
    )
    transport = FakeTransport([bad, bad])

    output, calls = propose(
        "Conflicting", PAIR, "x", llm=LLMClient(transport), pack=EMPTY, project_id=None
    )

    assert (output, calls) == (None, 2)
    assert "invents numbers (99)" in transport.calls[1][1]


# ── wording ─────────────────────────────────────────────────────────────────────────────────
def test_a_clean_draft_sends_no_lint_block() -> None:
    _, user = wording_messages(
        "When a user signs in, the system shall record the sign-in time.", pack=EMPTY
    )

    assert "<lint>" not in user


def test_an_unavailable_model_gives_no_wording_and_counts_the_call() -> None:
    suggestion, calls = improve(
        "It shall be fast.", llm=LLMClient(FakeTransport([])), pack=EMPTY, project_id=None
    )

    assert (suggestion, calls) == (None, 1)
