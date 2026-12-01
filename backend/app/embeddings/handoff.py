"""Hand-off signal for Dependent pairs (Heet — US-05, FR-09, NFR-37; ADR-30, ADR-35;
``eval/reports/nli_cross_encoder.md`` §6).

A requirement *depends on* another when it uses something the other establishes:

* a **stored value** — "e-mail a confirmation to the user" needs "store an e-mail address";
* a **configured value** — "retained for the period configured" needs "periods configurable";
* a **state** — "unlock a locked account" / "when an account is locked" needs "lock an account";
* a **capability** — "where multi-factor authentication is enabled" needs "support MFA";
* an **artifact** — "the monthly report shall include…" / "if the reset e-mail bounces" needs
  "send a monthly report" / "send a reset e-mail";
* a **retention value** — "at the end of its retention period" needs "entries retained for N".

This module finds those hand-offs by rule: each requirement's *produced* things (objects of
store / configure / lock / support / send… and "X shall be retained for …") are matched against
each other requirement's *presupposed* things (condition clauses, state participles, a definite
artifact that is extended, a message that needs an address, "its retention period"). Similarity
plays no part: the point is to reach dependencies worded differently (REQ-008/REQ-027 is never a
similarity candidate).

A hand-off is a hint, not a finding (DR-10): it widens what the classifier is asked and can keep
a Dependent verdict that the similarity gate would drop. Pure and deterministic; the worker and
``eval/`` call the same function.
"""

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Generic, NamedTuple, TypeVar

from app.embeddings.lexical import _normalised, _stem, content_terms

K = TypeVar("K")

HANDOFF_VERSION = "handoff-v1"
SIGNAL_HANDOFF = "handoff"

# A noun phrase: up to five words, ending before a preposition, verb, clause word or punctuation.
_NP = r"((?:[a-z0-9-]+ ){0,4}?[a-z0-9-]+?)"
_END = r"(?=\s+(?:for|to|by|with|in|on|at|after|before|within|when|if|until|shall|must|is|are|"
_END += r"has|have|reaches|bounces|fails|from|of|and|or|that|which)\b|[,.;:]|$)"
_DET = r"(?:(?:a|an|the|its|their|each|every|all)\s+)?"
_STATES = (
    r"locked|unlocked|suspended|disabled|enabled|verified|approved|archived|deleted|configured|"
    r"activated|deactivated|published|expired|closed|blocked|flagged"
)

# What a requirement establishes.
_PRODUCE_VALUE = re.compile(
    rf"\b(?:store|record|keep|maintain|save|hold)s?\s+{_DET}(?:verified\s+)?{_NP}{_END}"
)
_PRODUCE_CONFIG = re.compile(
    rf"\b{_DET}{_NP}\s+(?:shall|must)\s+be\s+(?:configurable|definable|set)\b"
)
_PRODUCE_CONFIG_VERB = re.compile(rf"\b(?:configure|define|set)s?\s+{_DET}{_NP}{_END}")
_PRODUCE_STATE = re.compile(
    r"\b(lock|unlock|suspend|disable|enable|verify|approve|archive|activate|deactivate|publish|"
    rf"block|flag)s?\s+{_DET}{_NP}{_END}"
)
_PRODUCE_STATE_PASSIVE = re.compile(rf"\b{_DET}{_NP}\s+(?:shall|must)\s+be\s+({_STATES})\b")
_PRODUCE_CAPABILITY = re.compile(rf"\b(?:support|provide|offer)s?\s+{_DET}{_NP}{_END}")
_PRODUCE_AVAILABLE = re.compile(rf"\b{_DET}{_NP}\s+(?:shall|must)\s+be\s+available\b")
_PRODUCE_ARTIFACT = re.compile(rf"\b(?:send|generate|produce|create|issue)s?\s+{_DET}{_NP}{_END}")
_PRODUCE_RETENTION = re.compile(rf"\b{_DET}{_NP}\s+(?:shall|must)\s+be\s+(?:retained|kept)\s+for\b")
_PRODUCE_RETENTION_VERB = re.compile(rf"\b(?:retain|keep)s?\s+{_DET}{_NP}\s+for\b")

# What a requirement presupposes.
_CONDITION = re.compile(
    rf"^(?:when|whenever|if|where|once|after|until|while)\s+{_DET}{_NP}\s+"
    rf"(?:is|are|has been|have been)\s+({_STATES})\b"
)
_CONDITION_EVENT = re.compile(
    rf"^(?:when|whenever|if|where|once|after|while)\s+{_DET}{_NP}\s+(?:reaches|bounces|fails|expires)"
)
_STATE_PARTICIPLE = re.compile(rf"\b(?:a|an|the|each|every|any)\s+({_STATES})\s+{_NP}{_END}")
_CONFIGURED_AFTER = re.compile(rf"\bthe\s+{_NP}\s+(configured|defined|set)\s+(?:for|by|in)\b")
_EXTENDED_ARTIFACT = re.compile(rf"^the\s+{_NP}\s+(?:shall|must)\s+(?:include|contain|list|show)\b")
_ITS_RETENTION = re.compile(r"\b(?:its|their|the)\s+retention\s+periods?\b")
_SENDS_EMAIL = re.compile(
    r"\b(?:shall|must|will|to)\s+(?:also\s+)?email\b|\bby email\b|\bsends?\b[^.]{0,40}?\bemails?\b"
)
_EMAIL_ADDRESS = frozenset({"email", "address"})


@dataclass(frozen=True)
class Handoff(Generic[K]):
    """``consumer`` uses something ``producer`` establishes, so it depends on it; ``what`` is the
    consumer's words that presuppose it ("when an account is locked")."""

    consumer: K
    producer: K
    what: str


def _fold(stem: str) -> str:
    return stem[:-1] + "y" if stem.endswith("i") else stem  # "entries" → "entri" → "entry"


def _stems(phrase: str) -> frozenset[str]:
    return frozenset(_fold(s) for s in content_terms(phrase))


def _head(phrase: str) -> str | None:
    words = [w for w in re.findall(r"[a-z][a-z0-9-]*", phrase) if len(w) >= 3]
    return _fold(_stem(words[-1])) if words else None


def produced(text: str) -> list[frozenset[str]]:
    """Things the requirement establishes, each as a set of stems (a state adds its verb stem)."""
    folded = _normalised(text)
    things: list[frozenset[str]] = []
    for pattern in (_PRODUCE_VALUE, _PRODUCE_CONFIG, _PRODUCE_CONFIG_VERB, _PRODUCE_CAPABILITY,
                    _PRODUCE_AVAILABLE, _PRODUCE_ARTIFACT):  # fmt: skip
        things += [_stems(m.group(1)) for m in pattern.finditer(folded)]
    for m in _PRODUCE_STATE.finditer(folded):
        things.append(_stems(m.group(2)) | {_stem(m.group(1))})
    for m in _PRODUCE_STATE_PASSIVE.finditer(folded):
        things.append(_stems(m.group(1)) | {_stem(m.group(2))})
    for pattern in (_PRODUCE_RETENTION, _PRODUCE_RETENTION_VERB):
        things += [_stems(m.group(1)) | {"retain", "period"} for m in pattern.finditer(folded)]
    if _PRODUCE_VALUE.search(folded) and "email" in content_terms(folded):
        things.append(_EMAIL_ADDRESS)
    return [t for t in things if t]


class Need(NamedTuple):
    """Something a requirement takes as given: its stems, the head stem a producer must contain
    (``None``: any), and the words of the requirement that presuppose it (the reviewer's hint)."""

    stems: frozenset[str]
    head: str | None
    phrase: str


def presupposed(text: str) -> list[Need]:
    """Things the requirement takes as given."""
    folded = _normalised(text)
    needs: list[Need] = []
    for m in _CONDITION.finditer(folded):
        needs.append(Need(_stems(m.group(1)) | {_stem(m.group(2))}, _head(m.group(1)), m.group(0)))
    for m in _CONDITION_EVENT.finditer(folded):
        needs.append(Need(_stems(m.group(1)), _head(m.group(1)), m.group(0)))
    for m in _STATE_PARTICIPLE.finditer(folded):
        needs.append(Need(_stems(m.group(2)) | {_stem(m.group(1))}, _head(m.group(2)), m.group(0)))
    for m in _CONFIGURED_AFTER.finditer(folded):
        needs.append(Need(_stems(m.group(1)), _head(m.group(1)), m.group(0)))
    for m in _EXTENDED_ARTIFACT.finditer(folded):
        needs.append(Need(_stems(m.group(1)), _head(m.group(1)), m.group(1)))
    if retention := _ITS_RETENTION.search(folded):
        needs.append(Need(frozenset({"retain", "period"}), None, retention.group(0)))
    if _SENDS_EMAIL.search(folded):
        needs.append(Need(_EMAIL_ADDRESS, None, "an e-mail address to send to"))
    return [need for need in needs if need.stems]


def _matches(need: frozenset[str], head: str | None, thing: frozenset[str]) -> bool:
    if head is not None and head not in thing:
        return False
    shared = need & thing
    return len(shared) >= min(2, len(need))


def handoffs(texts: Mapping[K, str], sources: Collection[K] | None = None) -> list[Handoff[K]]:
    """Every hand-off among ``texts``; with ``sources``, only those with a source on either side
    (posted requirements against their baseline). One per (consumer, producer)."""
    made = {key: produced(text) for key, text in texts.items()}
    needed = {key: presupposed(text) for key, text in texts.items()}
    found: dict[tuple[K, K], Handoff[K]] = {}
    for consumer, needs in needed.items():
        for need in needs:
            for producer, things in made.items():
                if producer == consumer or (consumer, producer) in found:
                    continue
                if sources is not None and consumer not in sources and producer not in sources:
                    continue
                if any(_matches(need.stems, need.head, thing) for thing in things):
                    found[(consumer, producer)] = Handoff(consumer, producer, need.phrase.strip())
    return list(found.values())
