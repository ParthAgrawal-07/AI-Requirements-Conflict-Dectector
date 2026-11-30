"""Segmenter edge rules (Bansil — US-02, FR-03, FR-04): long headings, long requirements with
and without a specification table, and empty chunks."""

import pytest

from app.ingestion.models import ExcludedText, RawSegment
from app.ingestion.segmentation import segmenter
from app.ingestion.segmentation.segmenter import Segmenter

pytestmark = pytest.mark.unit

LONG = "Unusually long; check that it was not merged with following text"


def _page(text: str) -> list[RawSegment]:
    return [
        RawSegment(
            text=text,
            source_document="spec.pdf",
            page_or_paragraph=1,
            location_type="page",
            order_index=0,
        )
    ]


def test_a_title_case_line_of_more_than_six_words_is_not_a_heading() -> None:
    assert segmenter._is_heading("Data Retention And Export Of Old Records") is False
    assert segmenter._is_heading("Data Retention And Export") is True


def test_a_long_requirement_without_a_table_is_flagged() -> None:
    text = "FR-1: The system shall record " + "every audited event " * 60

    [requirement] = Segmenter().segment(_page(text))

    assert requirement.id == "FR-1"
    assert requirement.needs_review is True
    assert requirement.review_reasons == (LONG,)


def test_a_long_specification_table_under_a_title_is_not_flagged() -> None:
    description = "Reports cover " + "the selected period and project " * 40
    text = f"FR-7: Export reports\n\nDescription | {description}\n\nInput | Date range"

    [requirement] = Segmenter().segment(_page(text))

    assert requirement.id == "FR-7"
    assert len(requirement.raw_text) > 1000
    assert "Input | Date range" in requirement.raw_text
    assert requirement.needs_review is False


def test_an_empty_chunk_is_neither_kept_nor_excluded() -> None:
    assert Segmenter._judge_unlabelled("", "Requirements") is None

    unit = segmenter._Unit(_page("")[0], heading=None, source_req_id=None)
    excluded: list[ExcludedText] = []

    assert Segmenter()._classify([unit], excluded) == []
    assert excluded == []
