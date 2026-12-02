"""Risk level of a change request (Madhav — US-34, ADR-17), written to kill the mutants that
survived the first mutation run: the affected-count edges (3 and 10), the ignored ``stale`` check,
and the exact reasons people read.
"""

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.consequences.checks import Check
from app.consequences.risk import MANY_AFFECTED, SOME_AFFECTED, assess

pytestmark = pytest.mark.unit


def _impact(affected: int) -> Any:
    return SimpleNamespace(affected=[uuid.uuid4() for _ in range(affected)])


def _check(key: str, status: str, message: str = "msg") -> Check:
    return Check(key=key, title=key, status=status, message=message)  # type: ignore[arg-type]


def test_the_published_thresholds() -> None:
    assert (SOME_AFFECTED, MANY_AFFECTED) == (3, 10)


@pytest.mark.parametrize(
    ("affected", "level", "reasons"),
    [
        (2, "low", ["No check raised a concern"]),
        (3, "medium", ["3 requirements are affected"]),
        (10, "medium", ["10 requirements are affected"]),
        (11, "high", ["11 requirements are affected"]),
    ],
)
def test_affected_count_edges(affected: int, level: str, reasons: list[str]) -> None:
    assert assess([], _impact(affected), {}) == (level, reasons)


def test_a_stale_check_is_not_a_risk_even_when_it_fails() -> None:
    assert assess([_check("stale", "fail")], _impact(0), {}) == (
        "low",
        ["No check raised a concern"],
    )


@pytest.mark.parametrize(
    ("count", "reason"),
    [(1, "1 new finding with the new text"), (2, "2 new findings with the new text")],
)
def test_new_findings_are_medium_with_a_counted_reason(count: int, reason: str) -> None:
    assert assess([], _impact(0), {"new": [{}] * count}) == ("medium", [reason])


def test_high_reasons_come_first_then_medium() -> None:
    checks = [_check("conflicts", "fail", "new conflict"), _check("deps", "warning", "soft")]
    level, reasons = assess(checks, _impact(3), {"new": [{}]})
    assert level == "high"
    assert reasons == [
        "new conflict",
        "soft",
        "3 requirements are affected",
        "1 new finding with the new text",
    ]


def test_a_protected_warning_is_high() -> None:
    assert assess([_check("protected", "warning", "protected")], _impact(0), {}) == (
        "high",
        ["protected"],
    )


def test_a_passing_check_adds_nothing() -> None:
    assert assess([_check("conflicts", "pass")], _impact(0), {})[0] == "low"
