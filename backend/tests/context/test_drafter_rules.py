"""Rules drafter edge cases: what is skipped and what falls back (Bansil — FR-104, FR-103)."""

import pytest

from app.context.brief import BriefValues
from app.context.drafter import draft_by_rules, select_sections
from app.ingestion import DocumentSection

pytestmark = pytest.mark.unit


def _section(heading: str | None, body: str, index: int = 0) -> DocumentSection:
    return DocumentSection(heading=heading, body=body, location="page 1", order_index=index)


def test_blank_and_unrelated_sections_are_not_selected() -> None:
    blank = _section("1.1 Purpose", "   \n ")
    appendix = _section("Appendix: change history", "v1 drafted.", 1)
    purpose = _section("Purpose", "Why the product exists.", 2)

    assert select_sections([blank, appendix, purpose]) == [purpose]


def test_a_section_with_no_column_feeds_the_purpose() -> None:
    values = draft_by_rules([_section("2 Overall Description", "First paragraph.\n\nSecond.")])

    assert values.purpose == "First paragraph."


def test_a_section_with_no_heading_feeds_the_purpose() -> None:
    assert draft_by_rules([_section(None, "Untitled intro.")]).purpose == "Untitled intro."


def test_sentences_are_not_actor_names() -> None:
    body = (
        "The system has three different classes of users today.\n"
        "- Customer: holds an account\n"
        "- Teller"
    )
    values = draft_by_rules([_section("User Classes", body)])

    assert values.actors == ["Customer", "Teller"]


def test_glossary_lines_without_a_definition_are_dropped() -> None:
    values = draft_by_rules([_section("Glossary", "OTP: One-time password\nJust a note")])

    assert values.glossary is not None
    assert [(g.term, g.meaning) for g in values.glossary] == [("OTP", "One-time password")]


def test_reference_lines_with_no_title_or_url_are_dropped() -> None:
    values = draft_by_rules([_section("References", "IEEE 830\n- ()\nhttps://rbi.org.in/x")])

    assert values.references is not None
    titles = [(r.title, str(r.url) if r.url else None) for r in values.references]
    assert titles == [("IEEE 830", None), ("https://rbi.org.in/x", "https://rbi.org.in/x")]


def test_values_the_brief_rejects_give_an_empty_draft() -> None:
    values = draft_by_rules([_section("References", "Bank portal http://a:99999999")])

    assert values == BriefValues()


def test_without_an_llm_client_the_worker_drafts_by_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.classification import llm_client
    from app.context.drafter import get_brief_drafter

    monkeypatch.setattr(llm_client, "get_llm_client", lambda: None)

    assert get_brief_drafter().llm is None
