"""Hand-off signal (``app.embeddings.handoff``): a requirement that uses what another establishes.

Examples come from an orders-and-shipping domain, not from benchmark v2.
"""

import pytest

from app.embeddings.handoff import handoffs, presupposed, produced

pytestmark = pytest.mark.unit


def _pairs(texts: dict[str, str], sources: set[str] | None = None) -> set[tuple[str, str]]:
    return {(h.consumer, h.producer) for h in handoffs(texts, sources)}


def test_a_stored_address_is_used_by_a_message() -> None:
    texts = {
        "store": "The shop shall store a delivery email address for every customer.",
        "send": "The shop shall email a dispatch notice to the customer.",
    }
    assert _pairs(texts) == {("send", "store")}


def test_a_state_another_rule_creates() -> None:
    texts = {
        "hold": "The system shall suspend an order when the payment fails twice.",
        "use": "When an order is suspended, the system shall notify the sales team.",
        "release": "The system shall release a suspended order after the customer pays.",
    }
    assert _pairs(texts) == {("use", "hold"), ("release", "hold")}


def test_a_configured_value() -> None:
    texts = {
        "set": "Delivery windows shall be configurable per region.",
        "use": "Orders shall be delivered within the window configured for their region.",
    }
    assert ("use", "set") in _pairs(texts)


def test_a_capability_that_is_presupposed() -> None:
    texts = {
        "offer": "The shop shall support gift wrapping.",
        "use": "Where gift wrapping is enabled, the invoice shall hide the item prices.",
    }
    assert _pairs(texts) == {("use", "offer")}


def test_an_artifact_that_is_extended_or_reacted_to() -> None:
    texts = {
        "make": "The system shall send a weekly sales summary to each store manager.",
        "extend": "The weekly sales summary shall include the number of returns.",
        "react": "If a weekly sales summary bounces, then the system shall alert the IT desk.",
    }
    assert {("extend", "make"), ("react", "make")} <= _pairs(texts)


def test_a_retention_value() -> None:
    texts = {
        "keep": "Invoices shall be retained for ten years.",
        "use": "When an invoice reaches the end of its retention period, it shall be archived.",
    }
    assert ("use", "keep") in _pairs(texts)


def test_a_shared_topic_alone_is_not_a_hand_off() -> None:
    texts = {
        "a": "The shop shall show the delivery date on the order page.",
        "b": "The shop shall show the order total on the order page.",
        "c": "Orders shall be packed in recyclable boxes.",
    }
    assert _pairs(texts) == set()


def test_the_e_mail_address_noun_is_not_a_message() -> None:
    needs = presupposed("The shop shall store a verified email address for every customer.")
    assert frozenset({"email", "address"}) not in [need.stems for need in needs]
    assert frozenset({"email", "address"}) in produced(
        "The shop shall store a verified email address for every customer."
    )


def test_sources_keep_pairs_with_a_source_on_either_side() -> None:
    texts = {
        "base-store": "The shop shall store a delivery email address for every customer.",
        "base-send": "The shop shall email an invoice to the customer.",
        "post": "The shop shall email a dispatch notice to the customer.",
    }
    assert _pairs(texts, {"post"}) == {("post", "base-store")}


def test_the_hint_is_the_consumer_s_own_words() -> None:
    texts = {
        "hold": "The system shall suspend an order when the payment fails twice.",
        "use": "When an order is suspended, the system shall notify the sales team.",
    }
    (found,) = handoffs(texts)
    assert found.what == "when an order is suspended"


def test_deterministic_and_order_independent() -> None:
    texts = {
        "hold": "The system shall suspend an order when the payment fails twice.",
        "use": "When an order is suspended, the system shall notify the sales team.",
    }
    reversed_texts = dict(reversed(list(texts.items())))
    assert _pairs(texts) == _pairs(reversed_texts) == _pairs(texts)
