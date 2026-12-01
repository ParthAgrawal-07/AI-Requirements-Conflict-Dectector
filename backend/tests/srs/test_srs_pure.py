"""Updated-SRS pure helpers (Bansil — US-61, FR-74, FR-106, FR-107, DR-25, NFR-38).

The template fallback for every narrative section, the quote reader of the fidelity check, the
readiness checklist without requirements, and the Celery task wrappers (session and LLM faked).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest

from app.context.brief import BriefValues, GlossaryEntry, ReferenceLink
from app.srs import fidelity, outline, readiness, tasks

pytestmark = pytest.mark.unit


def test_llm_sections_are_the_narrative_specs() -> None:
    assert outline.is_llm_section("1.1_purpose") is True
    assert outline.is_llm_section("3.1_functional") is False


def test_template_text_uses_the_brief_when_it_has_content() -> None:
    brief = BriefValues(
        scope_in="Booking visits.",
        scope_out="Billing.",
        glossary=[GlossaryEntry(term="Visit", meaning="A booked appointment")],
        references=[
            ReferenceLink(title="HIPAA", url="https://example.org/hipaa"),
            ReferenceLink(title="Clinic handbook"),
        ],
    )
    inputs: dict[str, Any] = {
        "change_log": ["Riya added REQ-4.", "Arjun merged RCR-2."],
        "decisions": [
            {"key": "ISS-1", "title": "Timeout", "decided_by": "Riya", "reason": "resolved"},
            {"key": "ISS-2", "title": "Export"},
        ],
    }

    assert outline.template_text("1.2_scope", brief, inputs) == (
        "Booking visits.\n\nOut of scope: Billing."
    )
    assert outline.template_text("1.3_definitions", brief, inputs) == (
        "- **Visit**: A booked appointment"
    )
    assert outline.template_text("1.4_references", brief, inputs) == (
        "- HIPAA — https://example.org/hipaa\n- Clinic handbook"
    )
    assert outline.template_text("4_changes", brief, inputs) == (
        "- Riya added REQ-4.\n- Arjun merged RCR-2."
    )
    assert outline.template_text("A_decisions", brief, inputs) == (
        "- ISS-1: Timeout — decided by Riya (resolved)\n"
        "- ISS-2: Export — decided by the decision owner"
    )


def test_template_text_placeholders_and_an_unknown_key() -> None:
    brief = BriefValues()

    assert outline.template_text("1.2_scope", brief, {}) == (
        "[To be written: what the product covers.]"
    )
    assert outline.template_text("A_decisions", brief, {}) == (
        "_No decisions were recorded on closed issues._"
    )
    assert outline.template_text("9_unknown", brief, {}) == "[To be written.]"


def test_quotes_end_at_the_first_line_that_is_not_quoted() -> None:
    body = "**REQ-1**\n\n> Users shall\n>   sign in.\nAfter\n>No space"

    assert fidelity.quotes(body) == ["Users shall sign in.", "No space"]


def test_readiness_without_requirements_has_nothing_to_block() -> None:
    db: Any = None  # never queried

    checks = readiness.check(db, [])

    assert [c.key for c in checks] == [
        "open_questions",
        "high_findings",
        "open_change_requests",
        "open_issues",
    ]
    assert readiness.blocking(checks) == []
    assert readiness._accepted_risk(db, {}) == set()


# ── Celery wrappers ─────────────────────────────────────────────────────────────────────────
@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch) -> object:
    fake = object()

    @contextmanager
    def scope() -> Iterator[object]:
        yield fake

    monkeypatch.setattr(tasks, "session_scope", scope)
    monkeypatch.setattr(tasks, "get_llm_client", lambda: "llm")
    return fake


def test_generate_task_returns_the_status_or_none(
    session: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    srs_id = uuid.uuid4()
    seen: list[tuple[object, uuid.UUID, object]] = []

    def generate(db: object, given: uuid.UUID, llm: object) -> object:
        seen.append((db, given, llm))
        return SimpleNamespace(status="draft") if len(seen) == 1 else None

    monkeypatch.setattr(tasks.generator, "generate", generate)

    assert tasks.generate_task.run(str(srs_id)) == "draft"
    assert tasks.generate_task.run(str(srs_id)) is None
    assert seen[0] == (session, srs_id, "llm")


def test_regenerate_task_returns_the_section_status_or_none(
    session: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    srs_id = uuid.uuid4()
    seen: list[tuple[object, uuid.UUID, str, object]] = []

    def regenerate(db: object, given: uuid.UUID, key: str, llm: object) -> object:
        seen.append((db, given, key, llm))
        return SimpleNamespace(status="pending") if len(seen) == 1 else None

    monkeypatch.setattr(tasks.service, "regenerate", regenerate)

    assert tasks.regenerate_task.run(str(srs_id), "1.1_purpose") == "pending"
    assert tasks.regenerate_task.run(str(srs_id), "1.1_purpose") is None
    assert seen[0] == (session, srs_id, "1.1_purpose", "llm")
