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

import re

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
