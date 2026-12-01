"""PDF reading order rebuilt from line positions (Bansil — US-02, FR-03).

White-box tests of ``pdf_layout`` on hand-placed lines: table rows split on requirement IDs,
fused cells cut at the cell edges of the rows around them, cell text wrapped below a loose row
put back in its cell, and list markers kept with their text.
"""

from typing import Any

import pytest

from app.ingestion.parsers import pdf_layout
from app.ingestion.parsers.pdf_layout import Line, Word, page_lines, read_page

pytestmark = pytest.mark.unit

SIZE = 10.0


def _line(
    x0: float,
    y0: float,
    text: str,
    *,
    words: tuple[Word, ...] | None = None,
    size: float = SIZE,
    block: int = 0,
) -> Line:
    """A line set at (x0, y0), one 10pt line tall, 5pt per character unless words are given."""
    words = words or (Word(x0, x0 + 5 * len(text), text),)
    return Line(x0, y0, words[-1].x1, y0 + SIZE, size, block, words)


class _FakePage:
    def __init__(self, raw: dict[str, Any]) -> None:
        self._raw = raw

    def get_text(self, option: str) -> dict[str, Any]:
        assert option == "rawdict"
        return self._raw


def _chars(text: str, x0: float) -> list[dict[str, Any]]:
    return [{"c": c, "bbox": (x0 + 5 * i, 0.0, x0 + 5 * (i + 1), SIZE)} for i, c in enumerate(text)]


def test_page_lines_skips_image_blocks_and_whitespace_only_lines() -> None:
    raw = {
        "blocks": [
            {"type": 1},  # an image
            {
                "type": 0,
                "lines": [
                    {"bbox": (0, 0, 20, 10), "spans": [{"size": 12.0, "chars": _chars("   ", 0)}]},
                    {
                        "bbox": (50, 20, 120, 30),
                        "spans": [{"size": 11.04, "chars": _chars("FR-1 Login", 50)}],
                    },
                ],
            },
        ]
    }

    lines = page_lines(_FakePage(raw))  # type: ignore[arg-type]

    assert len(lines) == 1
    assert lines[0].text == "FR-1 Login"
    assert lines[0].block == 1  # numbered by position among all blocks, images included
    assert lines[0].size == 11.0
    assert [w.text for w in lines[0].words] == ["FR-1 ", "Login"]
    assert lines[0].words[1].x0 == 75.0


def test_words_of_no_characters_or_only_spaces_is_empty() -> None:
    assert pdf_layout._words([]) == ()
    assert pdf_layout._words(_chars("  ", 0)) == ()


def test_a_bullet_set_apart_from_its_text_joins_the_text_column() -> None:
    bullet = _line(50, 0, "•")
    text = _line(70, 0, "Exports PDF")

    columns = pdf_layout._columns([bullet, text])

    assert columns == [[bullet, text]]
    assert pdf_layout._band([bullet, text]).is_row is False


def test_touching_table_rows_split_where_a_new_requirement_id_starts() -> None:
    lines = [
        _line(50, 0, "FR-1"),
        _line(150, 0, "Users log in"),
        _line(50, 10, "FR-2"),
        _line(150, 10, "Users log out"),
    ]

    blocks = read_page(lines, SIZE)

    assert [b.text for b in blocks] == ["FR-1 | Users log in", "FR-2 | Users log out"]
    assert (blocks[1].y0, blocks[1].y1) == (10, 20)


def test_a_row_without_a_second_id_is_not_split() -> None:
    band = pdf_layout._band([_line(50, 0, "FR-1"), _line(150, 0, "Login")])

    assert pdf_layout._split_on_ids(band) == [band]


def test_a_fused_line_between_two_rows_is_cut_at_their_cell_edges() -> None:
    fused = _line(
        50,
        30,
        "Input Dispatch",
        words=(Word(50, 80, "Input "), Word(150, 190, "Dispatch")),
    )
    lines = [
        _line(50, 0, "FR-1"),
        _line(150, 0, "Value one"),
        fused,
        _line(50, 60, "FR-3"),
        _line(150, 60, "Value three"),
    ]

    blocks = read_page(lines, SIZE)

    assert [b.text for b in blocks] == [
        "FR-1 | Value one",
        "Input | Dispatch",
        "FR-3 | Value three",
    ]


def test_row_edges_need_a_table_row_on_both_sides() -> None:
    row = pdf_layout._band([_line(50, 0, "A"), _line(150, 0, "B")])
    prose = pdf_layout._band([_line(50, 30, "Some prose")])

    assert pdf_layout._row_edges([row, prose], 1) == []
    assert pdf_layout._row_edges([prose, prose, row], 1) == []
    assert pdf_layout._row_edges([row, prose, row], 1) == [([50, 150], SIZE), ([50, 150], SIZE)]


def test_a_line_in_another_font_size_is_not_cut() -> None:
    fused = _line(50, 30, "A B", words=(Word(50, 55, "A "), Word(150, 155, "B")), size=14)
    band = pdf_layout._band([fused])

    assert pdf_layout._split_fused_cells(band, [([50.0, 150.0], SIZE)]) is band


def test_cut_at_refuses_lines_that_are_not_cells() -> None:
    words = (Word(50, 80, "Input "), Word(150, 190, "Dispatch"))
    off_edge = Line(60, 0, 190, 10, SIZE, 0, (Word(60, 80, "x "), *words[1:]))
    one_word = Line(50, 0, 80, 10, SIZE, 0, words[:1])
    overflowing = Line(50, 0, 190, 10, SIZE, 0, (Word(50, 160, "Wide "), Word(200, 220, "x")))

    assert pdf_layout._cut_at(off_edge, [150, 50]) is None  # starts off every edge
    assert pdf_layout._cut_at(one_word, [50, 150]) is None  # no word on an inner edge
    assert pdf_layout._cut_at(overflowing, [50, 150, 200]) is None  # first cell runs past 150


def test_cut_at_returns_one_line_per_cell() -> None:
    line = Line(50, 0, 190, 10, SIZE, 0, (Word(50, 80, "Input "), Word(150, 190, "Dispatch")))

    pieces = pdf_layout._cut_at(line, [150, 50])

    assert pieces is not None
    assert [(p.x0, p.x1, p.text) for p in pieces] == [(50, 80, "Input"), (150, 190, "Dispatch")]


def test_cell_text_wrapped_below_a_loose_row_goes_back_in_its_cell() -> None:
    lines = [
        _line(50, 0, "FR-1"),
        _line(150, 0, "Value that"),
        _line(150, 12, "wraps"),  # 2pt below the row: no touch, but within the wrap gap
    ]

    blocks = read_page(lines, SIZE)

    assert [b.text for b in blocks] == ["FR-1 | Value that wraps"]
    assert (blocks[0].y0, blocks[0].y1) == (0, 22)


@pytest.mark.parametrize(
    ("below", "why"),
    [
        (_line(150, 40, "far below"), "too far below the row"),
        (_line(100, 12, "between"), "not on a cell edge"),
        (_line(50, 12, "FR-2"), "a new requirement ID"),
    ],
)
def test_a_line_below_a_row_stays_its_own_band(below: Line, why: str) -> None:
    row = pdf_layout._band([_line(50, 0, "FR-1"), _line(150, 0, "Value")])

    assert pdf_layout._wraps_into(pdf_layout._band([below]), row) is False, why
