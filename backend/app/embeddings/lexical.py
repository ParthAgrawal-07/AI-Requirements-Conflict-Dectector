"""Lexical candidate signals (Heet — US-05 recall, FR-09, NFR-37; ADR-30 signals S2 and S4, ADR-35).

The embedding filter misses pairs that share their subject but not their wording: "When an account
is locked, email the owner" sits far from "Lock an account after five failed attempts", and "record
the sign-in" far from "log every successful login". Two cheap, deterministic signals reach them:

* **Shared rare terms** (S2) — each requirement's ``top`` neighbours by the IDF-weighted overlap of
  their content terms, counting only neighbours that share at least ``min_shared`` terms. Terms are
  lower-cased, lightly stemmed and folded through a small table of generic synonyms ("sign in",
  "log on" and "login" are one term; "record" and "log" are one; "remove" and "purge" are
  "delete"), so a rewording still overlaps. IDF is computed over the requirements passed in, so a
  word every requirement uses ("data") weighs little.
* **Opposed concepts** (S4) — one requirement says encrypted / hashed and the other plaintext;
  anonymised and names or e-mail addresses; retained and deleted; expires and stays active — and
  the two share at least one content term. Opposition decides nothing on its own: it only asks the
  classifier to look (DR-10).

Neither signal is evidence of an issue; they only widen what the classifier is asked about. Pure and
deterministic: the worker and ``eval/`` call the same functions on the same texts.
"""

import math
import re
from collections import defaultdict
from collections.abc import Hashable, Iterable, Mapping
from typing import TypeVar

K = TypeVar("K", bound=Hashable)

LEXICAL_VERSION = "lexical-v1"
SIGNAL_TERMS = "terms"
SIGNAL_OPPOSED = "opposed"

_PRINTED_ID = re.compile(r"^\s*[A-Za-z]+-\d+[:.)]?\s+")
# Multi-word synonyms, folded to one token before splitting into words.
_VERB_FORMS = r"(?:s|ed|ged|ing|ging)?"
_PHRASES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(rf"\b(?:log|sign){_VERB_FORMS}[\s-]?(?:out|off)\b|\blogouts?\b"), " logout "),
    (
        re.compile(rf"\b(?:log|sign){_VERB_FORMS}[\s-]?(?:in|on)s?\b|\b(?:signin|logon)s?\b"),
        " login ",
    ),
    (re.compile(r"\be-mail"), "email"),
    (re.compile(r"\b(?:plain|clear)[\s-]?text\b"), " plaintext "),
)
_SPACES = re.compile(r"\s+")
_WORD = re.compile(r"[a-z][a-z0-9-]*")
_STOP = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "to",
        "in",
        "on",
        "for",
        "by",
        "with",
        "without",
        "at",
        "from",
        "as",
        "is",
        "are",
        "be",
        "been",
        "being",
        "shall",
        "must",
        "should",
        "may",
        "can",
        "will",
        "would",
        "could",
        "not",
        "no",
        "any",
        "all",
        "each",
        "every",
        "its",
        "it",
        "their",
        "them",
        "they",
        "this",
        "that",
        "these",
        "those",
        "system",
        "user",
        "users",
        "when",
        "if",
        "then",
        "than",
        "within",
        "after",
        "before",
        "up",
        "least",
        "most",
        "more",
        "only",
        "also",
        "into",
        "per",
        "which",
        "who",
        "whose",
        "what",
        "how",
        "there",
        "other",
        "such",
        "via",
        "using",
        "use",
        "used",
        "able",
        "allow",
        "allowed",
        "time",
        "times",
        "new",
        "same",
        "one",
        "two",
        "three",
    ]
)
# Irregular or derived forms, read before stemming.
_WORD_SYNONYMS = {
    "kept": "retain",
    "keep": "retain",
    "keeps": "retain",
    "retention": "retain",
    "successful": "success",
    "successfully": "success",
    "succeeds": "success",
    "unsuccessful": "fail",
    "failure": "fail",
    "failures": "fail",
    "admin": "administrator",
    "admins": "administrator",
    "encryption": "encrypt",
    "passcode": "password",
    "written": "log",
}
# Generic synonyms on stems: the same act in other words.
_STEM_SYNONYMS = {
    "record": "log",
    "writ": "log",
    "remov": "delet",
    "eras": "delet",
    "purg": "delet",
    "destroy": "delet",
    "preserv": "retain",
}
_SUFFIXES = ("ations", "ation", "ing", "ed", "es", "s", "ly")
_KEEP_FINAL_S = ("ss", "us", "is")  # "process", "status", "analysis" are not plurals

_CONCEPTS: dict[str, re.Pattern[str]] = {
    "protected": re.compile(r"\bencrypt\w*|\bhash\w*|\bbcrypt\b|\baes(?:-\d+)?\b"),
    "plaintext": re.compile(r"\bplaintext\b|\bunencrypted\b"),
    "anonymous": re.compile(r"\banonymi[sz]\w*|\bpseudonymi[sz]\w*|\bde-?identified\b"),
    "personal": re.compile(
        r"\bfull names?\b|\bnames?\b|\bemail address\w*|\bphone numbers?\b|\bpersonal data\b"
    ),
    "retain": re.compile(r"\bretain\w*|\bretention\b|\bkept\b|\bkeep\w*|\barchiv\w*|\bpreserv\w*"),
    "delete": re.compile(r"\bdelet\w*|\bpurg\w*|\berase\w*|\bremoved? permanently\b|\bdestroy\w*"),
    "expire": re.compile(
        r"\bexpir\w*|\btime(?:s|d)? out\b|\bend (?:the |a |an |their )?(?:\w+'s )?sessions?\b"
    ),
    "persist": re.compile(
        r"\b(?:stay|remain)s? (?:active|login)\b|\buntil (?:\S+ ){0,3}logout\b"
        r"|\bnever expires?\b|\bindefinitely\b"
    ),
}
OPPOSED_CONCEPTS: tuple[tuple[str, str], ...] = (
    ("protected", "plaintext"),
    ("anonymous", "personal"),
    ("retain", "delete"),
    ("expire", "persist"),
)


def _normalised(text: str) -> str:
    folded = _PRINTED_ID.sub("", text).lower()
    for pattern, replacement in _PHRASES:
        folded = pattern.sub(replacement, folded)
    return _SPACES.sub(" ", folded).strip()


def _stem(word: str) -> str:
    word = _WORD_SYNONYMS.get(word, word)
    for suffix in _SUFFIXES:
        if suffix == "s" and word.endswith(_KEEP_FINAL_S):
            break
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)]
            if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "lsz":
                word = word[:-1]  # "logged" -> "log", "stopping" -> "stop"
            break
    if word.endswith("e") and len(word) > 4:
        word = word[:-1]  # "delete" and "deleted" share "delet"
    return _STEM_SYNONYMS.get(word, word)


def content_terms(text: str) -> frozenset[str]:
    """The requirement's content terms: stemmed, synonyms folded, stop words and IDs left out."""
    terms = set()
    for word in _WORD.findall(_normalised(text)):
        if word in _STOP or len(word) < 3:
            continue
        stem = _stem(word)
        if stem not in _STOP and len(stem) >= 3:
            terms.add(stem)
    return frozenset(terms)


def concepts(text: str) -> frozenset[str]:
    """The opposable concepts the requirement states (see :data:`OPPOSED_CONCEPTS`)."""
    folded = _normalised(text)
    return frozenset(name for name, pattern in _CONCEPTS.items() if pattern.search(folded))


def _opposed(a: frozenset[str], b: frozenset[str]) -> bool:
    return any((x in a and y in b) or (y in a and x in b) for x, y in OPPOSED_CONCEPTS)


def lexical_neighbours(
    texts: Mapping[K, str],
    sources: Iterable[K],
    *,
    top: int,
    min_shared: int,
    opposed: bool = True,
) -> list[tuple[K, K, str]]:
    """``(source, other, signal)`` for every source in ``sources`` (keys of ``texts``).

    ``texts`` is every requirement that can be paired, sources included. Each source gets its
    ``top`` neighbours by shared rare terms (signal :data:`SIGNAL_TERMS`), then every requirement
    that states an opposed concept and shares a term (:data:`SIGNAL_OPPOSED`). A pair can appear
    twice, once from each side, when both are sources; callers keep it once. Ties go to the
    requirement that comes first in ``texts``."""
    order = {key: position for position, key in enumerate(texts)}
    terms = {key: content_terms(text) for key, text in texts.items()}
    postings: dict[str, list[K]] = defaultdict(list)
    for key, words in terms.items():
        for word in words:
            postings[word].append(key)
    idf = {word: math.log(1 + len(texts) / len(keys)) for word, keys in postings.items()}
    stated = {key: concepts(text) for key, text in texts.items()} if opposed else {}

    found: list[tuple[K, K, str]] = []
    for source in sources:
        shared = _shared_terms(source, terms, postings)
        if top > 0:
            weight = {other: sum(idf[w] for w in words) for other, words in shared.items()}
            ranked = sorted(
                (other for other, words in shared.items() if len(words) >= min_shared),
                key=lambda other: (-weight[other], order[other]),
            )
            found.extend((source, other, SIGNAL_TERMS) for other in ranked[:top])
        if stated.get(source):
            found.extend(
                (source, other, SIGNAL_OPPOSED)
                for other in sorted(shared, key=order.__getitem__)
                if _opposed(stated[source], stated[other])
            )
    return found


def _shared_terms(
    source: K, terms: Mapping[K, frozenset[str]], postings: Mapping[str, list[K]]
) -> dict[K, list[str]]:
    """Every other requirement that shares a content term with ``source``, with those terms."""
    shared: dict[K, list[str]] = defaultdict(list)
    for word in terms.get(source, frozenset()):
        for other in postings[word]:
            if other != source:
                shared[other].append(word)
    return shared
