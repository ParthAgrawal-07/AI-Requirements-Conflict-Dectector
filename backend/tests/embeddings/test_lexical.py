"""Lexical candidate signals (Heet — US-05 recall; ADR-30 S2/S4, ADR-35). Pure functions, no DB."""

import pytest

from app.embeddings.lexical import (
    SIGNAL_OPPOSED,
    SIGNAL_TERMS,
    concepts,
    content_terms,
    lexical_neighbours,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Every sign-in shall be recorded.", "The system shall log each login."),
        ("Users signing in", "users who log on"),
        ("Deleted invoices", "invoices are removed"),
        ("Invoices are kept", "Invoice retention"),
        ("Failed payments are logged", "unsuccessful payment logging"),
    ],
)
def test_rewordings_share_their_terms(a: str, b: str) -> None:
    assert content_terms(a) & content_terms(b)


def test_stop_words_printed_ids_and_short_words_are_not_terms() -> None:
    terms = content_terms("REQ-014: The system shall be able to do it within 2 s.")
    assert terms == frozenset()


def test_plurals_and_verb_forms_stem_together_but_process_keeps_its_s() -> None:
    assert content_terms("orders ordered ordering") == {"order"}
    assert content_terms("the process") == content_terms("processes")


@pytest.mark.parametrize(
    ("text", "concept"),
    [
        ("Card numbers shall be encrypted with AES-256.", "protected"),
        ("Tokens are stored in clear text.", "plaintext"),
        ("Reports contain only anonymised figures.", "anonymous"),
        ("Each report lists the full name of every customer.", "personal"),
        ("Invoices shall be kept for ten years.", "retain"),
        ("Invoices are purged after a year.", "delete"),
        ("Kiosk sessions time out after a minute.", "expire"),
        ("Operators stay signed in until they log out.", "persist"),
    ],
)
def test_opposable_concepts_are_read(text: str, concept: str) -> None:
    assert concept in concepts(text)


def test_each_source_gets_its_top_neighbours_by_rare_shared_terms() -> None:
    texts = {
        "R1": "When a supplier certificate expires, the supplier shall be suspended.",
        "R2": "A suspended supplier shall be reactivated when its certificate is renewed.",
        "R3": "The supplier portal shall show the supplier name.",
        "R4": "Invoices shall be exported as PDF.",
    }
    found = lexical_neighbours(texts, ["R1"], top=1, min_shared=2, opposed=False)
    assert found == [("R1", "R2", SIGNAL_TERMS)]  # certificate + suspend beat "supplier" alone


def test_min_shared_and_top_zero_limit_the_term_signal() -> None:
    texts = {"R1": "Invoices shall be exported.", "R2": "Invoices shall be printed."}
    assert lexical_neighbours(texts, ["R1"], top=3, min_shared=2, opposed=False) == []
    assert lexical_neighbours(texts, ["R1"], top=3, min_shared=1, opposed=False) == [
        ("R1", "R2", SIGNAL_TERMS)
    ]
    assert lexical_neighbours(texts, ["R1"], top=0, min_shared=1, opposed=False) == []


def test_opposed_concepts_need_a_shared_term() -> None:
    texts = {
        "R1": "Card numbers shall be encrypted at rest.",
        "R2": "Card numbers shall be stored in plaintext for refunds.",
        "R3": "Log files shall be readable in plaintext.",
    }
    found = lexical_neighbours(texts, ["R1"], top=0, min_shared=1, opposed=True)
    assert found == [("R1", "R2", SIGNAL_OPPOSED)]  # R3 is plaintext too, but about nothing R1 says


def test_ties_go_to_the_requirement_listed_first() -> None:
    texts = {"R1": "Invoices shall be exported.", "R2": "Invoices.", "R3": "Invoices."}
    found = lexical_neighbours(texts, ["R1"], top=1, min_shared=1, opposed=False)
    assert found == [("R1", "R2", SIGNAL_TERMS)]
