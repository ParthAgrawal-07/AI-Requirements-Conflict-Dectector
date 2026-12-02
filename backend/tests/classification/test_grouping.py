"""One-vs-many grouping of candidate pairs (Keval — NFR-28, US-05, US-31): every pair is asked
exactly once, a posted requirement's pairs become one call, and a document needs far fewer calls
than pairs."""

import itertools

import pytest

from app.classification.grouping import PairGroup, plan_groups


def _covered(groups: list[PairGroup[str, str]]) -> list[str]:
    return sorted(pair for group in groups for pair in group.pairs)


def test_a_posted_requirement_and_its_neighbours_are_one_group() -> None:
    pairs = [(f"p{i}", "POST", f"REQ-{i}") for i in range(7)]

    (group,) = plan_groups(pairs, max_size=10)

    assert group.anchor == "POST"
    assert group.pairs == tuple(f"p{i}" for i in range(7))
    assert group.others == tuple(f"REQ-{i}" for i in range(7))


def test_the_anchor_may_be_either_side_of_a_pair() -> None:
    pairs = [("p1", "REQ-1", "POST"), ("p2", "POST", "REQ-2")]

    (group,) = plan_groups(pairs, max_size=10)

    assert (group.anchor, group.others) == ("POST", ("REQ-1", "REQ-2"))


def test_more_pairs_than_the_group_size_take_several_calls() -> None:
    pairs = [(f"p{i:02}", "POST", f"REQ-{i}") for i in range(23)]

    groups = plan_groups(pairs, max_size=10)

    assert [len(g.pairs) for g in groups] == [10, 10, 3]
    assert {g.anchor for g in groups} == {"POST"}
    assert _covered(groups) == sorted(p for p, _, _ in pairs)


def test_a_document_needs_far_fewer_calls_than_pairs() -> None:
    requirements = [f"REQ-{i}" for i in range(8)]
    pairs = [(f"{a}|{b}", a, b) for a, b in itertools.combinations(requirements, 2)]  # 28 pairs

    groups = plan_groups(pairs, max_size=10)

    assert _covered(groups) == sorted(p for p, _, _ in pairs)  # each pair exactly once
    assert all(len(g.pairs) <= 10 for g in groups)
    assert len(groups) <= len(requirements)  # 7 calls here, against 28


def test_every_pair_contains_its_group_anchor() -> None:
    pairs = [("p1", "A", "B"), ("p2", "B", "C"), ("p3", "C", "D"), ("p4", "E", "F")]

    groups = plan_groups(pairs, max_size=10)

    by_key = {key: (a, b) for key, a, b in pairs}
    for group in groups:
        for key, other in zip(group.pairs, group.others, strict=True):
            assert group.anchor in by_key[key] and other in by_key[key]
            assert other != group.anchor
    assert _covered(groups) == ["p1", "p2", "p3", "p4"]


def test_the_plan_is_deterministic_and_ties_go_to_the_requirement_seen_first() -> None:
    pairs = [("p1", "A", "B"), ("p2", "C", "D")]

    assert plan_groups(pairs, 10) == plan_groups(list(pairs), 10)
    assert [g.anchor for g in plan_groups(pairs, 10)] == ["A", "C"]


def test_a_group_size_of_one_is_one_call_per_pair() -> None:
    pairs = [("p1", "POST", "REQ-1"), ("p2", "POST", "REQ-2")]

    assert [g.pairs for g in plan_groups(pairs, max_size=1)] == [("p1",), ("p2",)]


def test_a_repeated_pair_is_asked_once() -> None:
    assert _covered(plan_groups([("p1", "A", "B"), ("p1", "A", "B")], 10)) == ["p1"]


def test_nothing_to_group() -> None:
    assert plan_groups([], 10) == []


def test_the_group_size_must_be_positive() -> None:
    with pytest.raises(ValueError):
        plan_groups([("p1", "A", "B")], 0)
