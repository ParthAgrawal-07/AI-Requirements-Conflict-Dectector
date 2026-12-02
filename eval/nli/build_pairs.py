"""Build NLI training pairs for a requirements cross-encoder (exploratory; open decision
"Advanced ML/DL depth"; see ``eval/reports/nli_zero_shot.md`` for why: zero-shot NLI calls most
same-subject requirement pairs a contradiction).

Sources:

* ``eval/nli/handwritten_pairs.jsonl`` — pairs written for this experiment (no LLM API call, no
  benchmark sentence): semantic and world-knowledge contradictions, paraphrases, refinements,
  and hard neutrals (different scope, negation without conflict, dependency-shaped pairs).
* ``FR_NFR_Dataset.xlsx`` (repository root, git-ignored)
  — ~6,000 single requirements, turned into pairs by rule:

  ======================  ==========================================================  ==============
  family                  construction                                                label
  ======================  ==========================================================  ==============
  numeric                 one number-with-unit changed, same subject                  contradiction
  negation                ``shall`` ↔ ``shall not``, same subject                     contradiction
  scoped-clash            both sides get the *same* scope prefix, then numeric/neg.   contradiction
  scoped-neutral          *different* scope prefixes, then numeric/negation edit      neutral
  paraphrase              synonym swaps, digits ↔ number words                        entailment ⇄
  refinement              sentence vs the same sentence for a narrower scope          A ⊨ B only
  same-project            two different sentences, close in the file, sharing terms   neutral
  reworded-clash          numeric/negation edit, then the edited side reworded        contradiction
  reworded-paraphrase     the sentence against a reworded copy of itself              entailment ⇄
  actor-swap              one actor replaced by another (optionally negated/reworded) neutral
  ======================  ==========================================================  ==============

The scope and actor families exist so the model cannot learn "a changed number" or "a *not*" as
the whole signal: the same edit is a contradiction for the same subject and neutral for different
ones (the REQ-004/REQ-020 shape of the labelling guide). The reworded families (v2) exist because
v1, trained only on near-identical contradictions and on differently worded neutrals, learned
"same wording → conflict, different wording → neutral" and scored reworded benchmark conflicts
near 0 (``eval/reports/nli_finetuned_v1.md``). ``handwritten_pairs_v2.jsonl`` adds reworded
numeric conflicts, reworded duplicates and near-identical neutrals for the same reason.

Labels follow the project's convention: two different numeric constraints on the same subject
conflict (labelling guide; REQ-021/REQ-023, P-04/REQ-026), even when one bound implies the other.

Leakage: a pair is dropped when either side shares a 6-word sequence with a benchmark v2
requirement, post or reworded pair. Splits are by source sentence, so no sentence is in both.

Output (git-ignored): ``eval/nli/data/train.jsonl``, ``val.jsonl`` and ``stats.json``; one row
per ordered pair: ``{"premise", "hypothesis", "label", "family", "group"}``.

Usage::

    python eval/nli/build_pairs.py           # from the repository root
"""

import csv
import random
import re
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "eval" / "nli"
DATA = HERE / "data"
BENCHMARK = ROOT / "eval" / "benchmark_v2"
SEED = 314
HANDWRITTEN_REPEAT = 3  # hand-written pairs are the cleanest signal; seen three times in training
VAL_SHARE = 0.10

CAPS = {  # pairs per family, before both orders are added
    "numeric": 450,
    "negation": 450,
    "scoped-clash": 350,
    "scoped-neutral": 700,
    "paraphrase": 350,
    "refinement": 350,
    "same-project": 700,
    "cross-project": 200,
    "reworded-clash": 700,
    "reworded-paraphrase": 500,
    "actor-swap": 600,
}

ACTORS = [
    "user", "administrator", "customer", "manager", "student", "teacher", "doctor", "nurse",
    "driver", "operator", "clerk", "guest", "member", "employee", "supervisor", "agent", "vendor",
    "patient", "librarian", "cashier", "technician", "auditor", "instructor", "seller", "buyer",
]  # fmt: skip
ACTOR = re.compile(rf"\b({'|'.join(ACTORS)})(s?)\b", re.IGNORECASE)
QUANTIFIER = re.compile(r"\b(all|every|any|each|no|only|both)\b", re.IGNORECASE)
FILLERS = [
    "As agreed with the stakeholders, ", "In accordance with the specification, ",
    "To meet the project goals, ", "As part of the release, ",
]  # fmt: skip
SUBJECT_MODAL = re.compile(r"^(?P<subj>[A-Za-z][^,;:]{1,60}?)\s+(?:shall|must)(?P<neg>\s+not)?\s+(?P<rest>.+)$", re.I)

SCOPES = [
    ("For guest users", "For registered users"),
    ("For administrators", "For regular users"),
    ("On the mobile app", "On the web portal"),
    ("During peak hours", "Outside peak hours"),
    ("For internal staff", "For external partners"),
    ("In the test environment", "In the production environment"),
    ("For premium customers", "For free-tier customers"),
    ("For domestic orders", "For international orders"),
    ("During scheduled maintenance", "During normal operation"),
    ("For batch jobs", "For interactive requests"),
    ("For new customers", "For existing customers"),
    ("In offline mode", "In online mode"),
]

UNIT = (
    r"(?:milli)?seconds?|secs?|ms|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?|"
    r"%|percent|[KMGT]B|bytes?|users?|characters?|times|attempts?|records?|pages?|items?|"
    r"km|kilometers?|meters?|metres?|miles?|inches?|feet|kg|grams?|pounds?|degrees?|"
    r"transactions?|requests?|sessions?|clicks?|steps?|digits?"
)
NUMBER_WITH_UNIT = re.compile(rf"\b(\d+(?:\.\d+)?)\s?({UNIT})\b", re.IGNORECASE)
MODAL = re.compile(r"\b(shall|must)\b(?!\s+not\b)", re.IGNORECASE)
MODAL_NOT = re.compile(r"\b(shall|must)\s+not\b", re.IGNORECASE)
NEGATIVE = re.compile(r"\b(not|never|no|cannot|can't|won't|neither|nor|without|only)\b", re.I)

SYNONYMS = [
    (r"\bshall\b", "must"), (r"\bmust\b", "shall"),
    (r"\bdisplay\b", "show"), (r"\bdisplays\b", "shows"), (r"\bshow\b", "display"),
    (r"\ballow\b", "permit"), (r"\ballows\b", "permits"), (r"\bpermit\b", "allow"),
    (r"\bmodify\b", "change"), (r"\bdelete\b", "remove"), (r"\bremove\b", "delete"),
    (r"\bselect\b", "choose"), (r"\bprovide\b", "offer"),
    (r"\bnotify\b", "inform"), (r"\bat least\b", "no less than"), (r"\bat most\b", "no more than"),
    (r"\bno more than\b", "at most"), (r"\bupdate\b", "refresh"), (r"\bcreate\b", "add"),
    (r"\bin order to\b", "to"), (r"\bthe user\b", "the end user"), (r"\bapplication\b", "app"),
    (r"\bstore\b", "save"), (r"\bsave\b", "store"), (r"\bsearch for\b", "look up"),
]
NUMBER_WORDS = {
    "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven",
    "8": "eight", "9": "nine", "10": "ten", "12": "twelve", "24": "twenty-four", "30": "thirty",
    "60": "sixty",
}
STOP = set(
    "the a an and or of to in on for with by from at as is are be been shall must will should may "
    "can could would system user users able that this which these those each every all any its "
    "their there into than then also such other only more most product application software "
    "allow provide support data information".split()
)


# ── inputs ──────────────────────────────────────────────────────────────────────────────────
def read_xlsx(path: Path) -> list[dict[str, object]]:
    """Column A (text) and B (FR/NFR) of the first sheet, without openpyxl."""
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(path) as book:
        shared = [
            "".join(t.text or "" for t in si.iter(f"{ns}t"))
            for si in ET.fromstring(book.read("xl/sharedStrings.xml")).findall(f"{ns}si")
        ]
        sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    rows: list[dict[str, object]] = []
    for index, row in enumerate(sheet.iter(f"{ns}row")):
        values = []
        for cell in row.findall(f"{ns}c")[:2]:
            v = cell.find(f"{ns}v")
            text = "" if v is None or v.text is None else v.text
            values.append(shared[int(text)] if cell.get("t") == "s" and text else text)
        if index and values and values[0].strip():
            rows.append({"i": index - 1, "text": " ".join(values[0].split()),
                         "type": values[1] if len(values) > 1 else ""})  # fmt: skip
    return rows


def sentences() -> list[dict[str, object]]:
    source = ROOT / "FR_NFR_Dataset.xlsx"
    if not source.exists():
        raise SystemExit(f"{source} missing: put FR_NFR_Dataset.xlsx in the repository root")
    return [r for r in read_xlsx(source) if 6 <= len(str(r["text"]).split()) <= 45]


def benchmark_ngrams(n: int = 6) -> set[str]:
    texts = [
        line.split(":", 1)[1]
        for line in (BENCHMARK / "srs_planted.md").read_text(encoding="utf-8").splitlines()
        if re.match(r"REQ-\d+:", line)
    ]
    with (BENCHMARK / "posts.csv").open(encoding="utf-8") as handle:
        texts += [row["text"] for row in csv.DictReader(handle)]
    with (BENCHMARK / "below_threshold.csv").open(encoding="utf-8") as handle:
        texts += [row[s] for row in csv.DictReader(handle) for s in ("a_text", "b_text")]
    return {g for t in texts for g in ngrams(t, n)}


def ngrams(text: str, n: int = 6) -> Iterator[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    for i in range(len(words) - n + 1):
        yield " ".join(words[i : i + n])


# ── edits ───────────────────────────────────────────────────────────────────────────────────
def scoped(scope: str, text: str) -> str:
    keep = len(text) > 1 and text[1].isupper()  # an acronym ("API …") keeps its capital
    return f"{scope}, {text if keep else text[0].lower() + text[1:]}"


def change_number(text: str, rng: random.Random) -> str | None:
    matches = list(NUMBER_WITH_UNIT.finditer(text))
    if len(matches) != 1:
        return None
    m = matches[0]
    value = float(m.group(1))
    factor = rng.choice([0.5, 2, 3, 5, 10]) if value > 1 else rng.choice([2, 5, 10])
    new = value * factor
    if m.group(2) == "%" or m.group(2).lower() == "percent":
        new = rng.choice([v for v in (50, 75, 90, 95, 99, 99.9, 99.99) if v != value])
    shown = str(int(new)) if float(new).is_integer() else f"{new:g}"
    if shown == m.group(1):
        return None
    return text[: m.start(1)] + shown + text[m.end(1) :]


def flip_modal(text: str) -> str | None:
    if len(MODAL_NOT.findall(text)) == 1 and len(MODAL.findall(text)) == 0:
        return MODAL_NOT.sub(lambda m: m.group(1), text, count=1)
    if len(MODAL.findall(text)) == 1 and not NEGATIVE.search(text):
        return MODAL.sub(lambda m: f"{m.group(1)} not", text, count=1)
    return None


def paraphrase(text: str, rng: random.Random) -> str | None:
    out, changed = text, 0
    for pattern, repl in rng.sample(SYNONYMS, len(SYNONYMS)):
        if changed >= 2:
            break
        new = re.sub(pattern, repl, out, count=1, flags=re.IGNORECASE)
        if new != out:
            out, changed = new, changed + 1
    for digit, word in NUMBER_WORDS.items():
        if re.search(rf"\b{digit}\b", out) and rng.random() < 0.7:
            out, changed = re.sub(rf"\b{digit}\b", word, out, count=1), changed + 1
            break
    return out if changed and out != text else None


def lower_first(text: str) -> str:
    return text if len(text) > 1 and text[1].isupper() else text[0].lower() + text[1:]


def reword(text: str, rng: random.Random) -> str | None:
    """Change the sentence's shape, not its meaning: "X shall Y" → "It is required that X Y" or
    "X is/are required to Y", or a meaning-neutral opening clause; then synonym swaps."""
    m = SUBJECT_MODAL.match(text)
    if m:
        subj, rest, neg = m.group("subj"), m.group("rest"), m.group("neg")
        plural = re.search(r"[^s]s$", subj.split()[-1]) is not None
        if rng.random() < 0.5:
            shaped = f"It is required that {lower_first(subj)} {'not ' if neg else ''}{rest}"
        else:
            verb = "are" if plural else "is"
            shaped = f"{subj} {verb} {'not ' if neg else ''}required to {rest}"
            if neg:
                shaped = f"{subj} {verb} required not to {rest}"
    else:
        shaped = rng.choice(FILLERS) + lower_first(text)
    return paraphrase(shaped, rng) or shaped


def swap_actor(text: str, rng: random.Random) -> str | None:
    """Another actor as the subject: a different subject, so no conflict. Only the subject is
    swapped, and never under a quantifier ("only users", "all users" — swapping those can make
    a real conflict: "only X may" vs "only Y may")."""
    subject = SUBJECT_MODAL.match(text)
    if subject is None or QUANTIFIER.search(subject.group("subj")) or NEGATIVE.search(text):
        return None
    matches = list(ACTOR.finditer(text, 0, subject.end("subj")))
    if len(matches) != 1 or len(ACTOR.findall(text)) != 1:
        return None
    m = matches[0]
    new = rng.choice([a for a in ACTORS if a != m.group(1).lower()])
    if m.group(1)[0].isupper():
        new = new.capitalize()
    return text[: m.start()] + new + m.group(2) + text[m.end() :]


def content(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in STOP}
