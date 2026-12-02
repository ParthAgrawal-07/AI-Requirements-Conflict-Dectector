"""Grouping candidate pairs into one-vs-many LLM calls (Keval — US-05, US-31; NFR-28).

Every candidate pair used to cost one LLM call. A requirement usually sits in several pairs — a
posted requirement is in *all* of its run's pairs — so the pairs that share a requirement can be
asked in **one** call: that requirement (the *anchor*) against the other side of each pair.

:func:`plan_groups` covers every pair exactly once, greedily: the requirement in the most pairs
not yet covered becomes the next anchor and takes up to ``max_size`` of them. A posted
requirement's run (all pairs share it) therefore becomes ``ceil(pairs / max_size)`` calls; a
document run becomes roughly one call per requirement that has neighbours, instead of one per pair.

Pure and deterministic (ties go to the requirement seen first), so a re-run, the benchmark and
the worker plan the same groups for the same pairs.
"""

from collections import Counter
from collections.abc import Hashable, Sequence
from dataclasses import dataclass, field
from typing import Generic, TypeVar

P = TypeVar("P", bound=Hashable)  # a pair's key, e.g. a CandidatePair id
R = TypeVar("R", bound=Hashable)  # a requirement's key


@dataclass(frozen=True)
class PairGroup(Generic[P, R]):
    """``anchor`` against the other requirement of each pair in ``pairs`` (in input order)."""

    anchor: R
    pairs: tuple[P, ...]
    others: tuple[R, ...] = field(default=())


def plan_groups(pairs: Sequence[tuple[P, R, R]], max_size: int) -> list[PairGroup[P, R]]:
    """Group ``(pair key, requirement a, requirement b)`` triples by a shared requirement.

    Every pair lands in exactly one group of at most ``max_size`` pairs; a requirement can anchor
    more than one group when it has more pairs than that."""
    if max_size < 1:
        raise ValueError("max_size must be at least 1")
    remaining = list(dict.fromkeys(pairs))  # input order, duplicates dropped
    first_seen: dict[R, int] = {}
    for _, a, b in remaining:
        first_seen.setdefault(a, len(first_seen))
        first_seen.setdefault(b, len(first_seen))
    groups: list[PairGroup[P, R]] = []
    while remaining:
        degree: Counter[R] = Counter()
        for _, a, b in remaining:
            degree[a] += 1
            degree[b] += 1
        anchor = min(degree, key=lambda r: (-degree[r], first_seen[r]))
        taken = [pair for pair in remaining if anchor in (pair[1], pair[2])][:max_size]
        groups.append(
            PairGroup(
                anchor=anchor,
                pairs=tuple(key for key, _, _ in taken),
                others=tuple(b if a == anchor else a for _, a, b in taken),
            )
        )
        chosen = set(taken)
        remaining = [pair for pair in remaining if pair not in chosen]
    return groups
