"""Ingestion edge cases (Bansil — US-01, US-02, FR-01, FR-02): table rows without blank or
merged duplicate cells, unknown formats without a hint, unknown body blocks, and the
readable ``RawSegment`` repr used in logs."""

from pathlib import Path
from types import SimpleNamespace

import docx
import pytest

from app.ingestion.models import RawSegment
from app.ingestion.parsers import docx_parser
from app.ingestion.parsers.docx_parser import DOCXParser
from app.ingestion.pipeline import ingest_document

pytestmark = pytest.mark.unit


def test_a_table_row_skips_blank_cells_and_merged_duplicates(tmp_path: Path) -> None:
    path = tmp_path / "table.docx"
    document = docx.Document()
    table = document.add_table(rows=1, cols=4)
    cells = table.rows[0].cells
    cells[0].text = "REQ-001"
    cells[1].text = ""
    cells[2].text = "The system shall log logins."
    cells[3].text = "The system shall log logins."  # a merged cell repeats its text
    document.save(str(path))

    segments = DOCXParser().parse(str(path))

    assert [s.text for s in segments] == ["REQ-001 | The system shall log logins."]


def test_an_unknown_suffix_is_refused_without_a_hint(tmp_path: Path) -> None:
    path = tmp_path / "notes.xyz"
    path.write_text("REQ-001 The system shall log logins.", encoding="utf-8")

    with pytest.raises(ValueError) as parser_error:
        DOCXParser().parse(str(path))
    with pytest.raises(ValueError) as pipeline_error:
        ingest_document(str(path))

    assert str(parser_error.value) == "Unsupported file format for DOCXParser: '.xyz'."
    assert str(pipeline_error.value) == "Unsupported file format: '.xyz'."


def test_body_blocks_that_are_neither_paragraphs_nor_tables_are_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "odd.docx"
    real = docx.Document()
    paragraph = real.add_paragraph("REQ-001: The system shall log logins.")
    real.save(str(path))
    fake = SimpleNamespace(iter_inner_content=lambda: [object(), paragraph])
    monkeypatch.setattr(docx_parser.docx, "Document", lambda _path: fake)

    segments = DOCXParser().parse(str(path))

    assert [(s.text, s.page_or_paragraph, s.order_index) for s in segments] == [
        ("REQ-001: The system shall log logins.", 1, 0)
    ]


def test_the_repr_previews_the_text_on_one_line() -> None:
    segment = RawSegment(
        text="Line one\nline two " + "x" * 80,
        source_document="srs.pdf",
        page_or_paragraph=3,
        location_type="page",
        order_index=7,
    )

    shown = repr(segment)

    assert shown.startswith("RawSegment(source='srs.pdf', page_or_para=3, order=7, text=")
    assert "Line one\\\\nline two" in shown
    assert shown.endswith("...)")
    assert "x" * 60 not in shown
