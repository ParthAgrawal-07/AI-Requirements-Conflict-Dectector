"""Export rendering edges (Bansil — US-41, US-59, US-61, FR-74, FR-107, DR-22, DR-25).

The Markdown subset's block switches, rules and unknown blocks in DOCX and PDF, the SRS title page
of an overridden readiness check and of an unaccepted AI draft, and an empty open-items report.
"""

import io
import uuid
from datetime import UTC, datetime

import pymupdf
import pytest
from docx import Document as DocxDocument

from app.export import markdown, open_items, srs_docx, srs_pdf, template
from app.export.markdown import Block, parse
from app.models.srs import SrsDocument, SrsSection

pytestmark = pytest.mark.unit


def test_a_quote_ends_a_paragraph_and_a_bullet_list() -> None:
    blocks = parse("Intro line\n> quoted\n- item\n> again")

    assert [(b.kind, b.text, b.items) for b in blocks] == [
        ("paragraph", "Intro line", []),
        ("quote", "quoted", []),
        ("bullets", "", ["item"]),
        ("quote", "again", []),
    ]


def test_rules_bullets_after_a_paragraph_and_continuation_lines() -> None:
    blocks = parse("Para\n- first\n  wrapped on\n- second\n***\n---")

    assert [(b.kind, b.text, b.items) for b in blocks] == [
        ("paragraph", "Para", []),
        ("bullets", "", ["first wrapped on", "second"]),
        ("rule", "", []),
        ("rule", "", []),
    ]


def test_rules_render_in_docx_and_pdf() -> None:
    text = "# Title\n\nBefore\n\n---\n\nAfter"

    paragraphs = [
        p.text for p in DocxDocument(io.BytesIO(srs_docx.render(text, title="T"))).paragraphs
    ]
    assert paragraphs == ["Title", "Before", "", "After"]
    assert "<hr/>" in srs_pdf.to_html(text)


def test_an_unknown_block_kind_renders_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    odd = Block("table", "cells")  # type: ignore[arg-type]
    monkeypatch.setattr(srs_docx, "parse", lambda _md: [odd])
    monkeypatch.setattr(srs_pdf, "parse", lambda _md: [odd])

    document = DocxDocument(io.BytesIO(srs_docx.render("x", title="T")))
    assert all("cells" not in p.text for p in document.paragraphs)
    assert srs_pdf.to_html("x") == ""
    pdf = pymupdf.open(stream=srs_pdf.render("x", title="T"), filetype="pdf")
    assert "cells" not in pdf.load_page(0).get_text()


def _document(**extra: object) -> SrsDocument:
    values: dict[str, object] = {
        "id": uuid.uuid4(),
        "project_id": uuid.uuid4(),
        "baseline_revision": 3,
        "status": "draft",
    }
    values.update(extra)
    return SrsDocument(**values)


def _section(**extra: object) -> SrsSection:
    values: dict[str, object] = {
        "key": "1.1_purpose",
        "order": 1,
        "title": "1.1 Purpose",
        "kind": "narrative",
        "body": "Why.",
        "source": "llm",
        "status": "pending",
    }
    values.update(extra)
    return SrsSection(**values)


def test_an_overridden_draft_says_so_and_marks_unaccepted_ai_text() -> None:
    document = _document(override_reason="Pilot deadline")
    sections = [
        _section(),
        _section(key="1.2_scope", order=2, title="1.2 Scope", status="accepted"),
        _section(key="1.4_references", order=3, title="1.4 References", source="system"),
    ]

    text = template.srs_markdown(
        document, sections, project_name="Clinic", baseline_label=None, published_by=None,
        excluded={},
    )  # fmt: skip

    assert "**SRS draft** · Baseline revision 3\n" in text
    assert (
        "_Generated with open items (readiness overridden: Pilot deadline); see Appendix B._"
        in text
    )
    assert "### 1.1 Purpose (AI draft — not yet accepted)" in text
    assert "### 1.2 Scope\n" in text
    assert "### 1.4 References\n" in text


def test_a_published_srs_never_marks_ai_text_as_a_draft() -> None:
    document = _document(
        status="published",
        version_label="v1.1",
        published_at=datetime(2027, 1, 3, tzinfo=UTC),
    )

    text = template.srs_markdown(
        document, [_section()], project_name="Clinic", baseline_label="v1", published_by=None,
        excluded={},
    )  # fmt: skip

    assert "**SRS v1.1** · Baseline revision 3 (snapshot “v1”) · Published 03 Jan 2027\n" in text
    assert "### 1.1 Purpose\n" in text
    assert "not yet accepted" not in text


def test_an_empty_open_items_report_says_none_everywhere() -> None:
    report = open_items.OpenItems(
        project_name="Clinic",
        baseline_revision=2,
        baseline_label=None,
        generated_at=datetime(2027, 1, 3, 9, 30, tzinfo=UTC),
    )

    text = open_items.to_markdown(report)

    assert "**For baseline revision 2** · generated 03 Jan 2027 09:30 UTC" in text
    assert text.count("_None._") == 5
    assert open_items._label(None) == "?"


def test_quote_lines_keeps_blank_lines_verbatim() -> None:
    assert markdown.quote_lines("a\n\nb") == "> a\n>\n> b"
    assert markdown.quote_lines("") == ">"
