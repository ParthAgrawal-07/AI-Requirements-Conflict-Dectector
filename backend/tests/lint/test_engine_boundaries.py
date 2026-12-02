"""Boundaries of the lint score (Keval — US-51, FR-82, NFR-34), written to kill the mutants that
survived the first mutation run: the exact band edges (80 and 50), the info weight, the floor at 0,
and that an empty match skips only itself.
"""

import re

import pytest

from app.lint import engine
from app.lint.engine import LintIssue, Rule, lint, score_of

pytestmark = pytest.mark.unit


def _issues(*severities: str) -> list[LintIssue]:
    return [
        LintIssue(
            rule_id=f"r{i}",
            category="c",
            severity=s,
            start=0,
            end=1,
            match="x",  # type: ignore[arg-type]
            message="m",
            hint="h",
        )
        for i, s in enumerate(severities)
    ]


@pytest.mark.parametrize(
    ("severities", "score", "quality"),
    [
        (["warning", "warning"], 80, "good"),  # exactly 80 is still good
        (["warning", "warning", "info"], 77, "fair"),  # one info costs exactly 3
        (["error", "error"], 50, "fair"),  # exactly 50 is still fair
        (["error", "error", "info"], 47, "poor"),
        (["info"] * 7, 79, "fair"),
        (["error"] * 5, 0, "poor"),  # never below 0
        (["error"] * 4, 0, "poor"),
    ],
)
def test_score_band_edges(severities: list[str], score: int, quality: str) -> None:
    assert score_of(_issues(*severities)) == (score, quality)


def test_an_empty_match_is_skipped_but_later_matches_of_the_rule_are_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rule = Rule(
        id="x.any", category="c", pattern=re.compile("x*"), message="m", hint="h", severity="info"
    )
    monkeypatch.setattr(engine, "rules", lambda: (rule,))
    result = lint("axbxx")
    assert [(i.start, i.end, i.match) for i in result.issues] == [(1, 2, "x"), (3, 5, "xx")]
    assert (result.score, result.quality) == (94, "good")
