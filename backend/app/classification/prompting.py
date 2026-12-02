"""Load the versioned classification prompts and fill them in (Role 3).

Prompt text lives in ``prompts/<kind>_<version>_{system,user}.md`` rather than in Python
strings, so a prompt change shows up as a clean diff and old versions stay reproducible
for benchmark runs. Templates use ``string.Template`` (``$name``) instead of ``str.format``
because the embedded JSON Schema is full of ``{`` and ``}``.

Every message builder returns ``(system_prompt, user_prompt)``; actually calling the LLM is
the classifier's job (Sprint 2).
"""

import html
import json
import re
from functools import cache
from pathlib import Path
from string import Template

from pydantic import BaseModel

from app.classification.schemas import (
    GroupClassificationOutput,
    HandoffVerification,
    PairClassificationOutput,
    RequirementInput,
    SingleClassificationOutput,
)

PROMPTS_DIR = Path(__file__).parent / "prompts"
PROMPT_VERSION = "v6"  # pair classification (ADR-35; v2 before 22 Nov 2026)
# One requirement against several others in one call (``build_group_messages``).
GROUP_PROMPT_VERSION = "v3"  # ADR-35; v1 before 22 Nov 2026
GROUP_PROMPT_LABEL = f"group-{GROUP_PROMPT_VERSION}"  # stored as findings.prompt_version
# Which pair version's category sections each group version composes. Pinned, so a recorded group
# run replays exactly whatever pair version is active.
GROUP_PAIR_SECTIONS = {"v1": "v2", "v2": "v5", "v3": "v6"}
# Per-section overrides for pair prompt versions: v3 only rewrites the Dependent section
# (presupposition), so Conflicting and Duplicate — precision 1.00 in the live run — keep their v1
# text. Switched on only once it is measured.
PAIR_SECTION_OVERRIDES: dict[str, tuple[tuple[str, str], ...]] = {
    "v3": (("dependent", "v2"),),
    # v4: v3 plus no dependence on basic capabilities or on a more general requirement
    "v4": (("dependent", "v3"),),
    # v5 (ADR-35): every section follows the labelling guide's coverage test, plus a decision
    # order in the system prompt. Conflicting: an extra step is not a conflict, a limit against
    # no limit is; Duplicate: the same capability stated where it is used; Dependent: v3's
    # presupposition with data / state / feature, complementary reactions excluded.
    "v5": (("conflict", "v2"), ("duplicate", "v2"), ("dependent", "v4")),
    # v6: v5 measured on dev (eval/reports/accuracy_hybrid.md). Conflicting keeps v1's rules with
    # examples from another domain (v1's were benchmark sentences; v2's extra bullets lost a conflict
    # and fixed none); Duplicate v2 kept; Dependent only in three forms, never on a basic
    # capability or a more specific case.
    "v6": (("conflict", "v3"), ("duplicate", "v2"), ("dependent", "v5")),
}
# Single-requirement checks (Ambiguous / Incomplete) are versioned on their own. v3 rewrites their
# category sections after the first live run; it beat v2 on the dev split (macro F1 0.517 -> 0.926)
# and on the held-out split, read once (0.353 -> 0.695): eval/reports/s6_live_classification.md.
SINGLE_PROMPT_VERSION = "v3"
# The hand-off check (``build_handoff_messages``): does A use what B establishes?
HANDOFF_PROMPT_VERSION = "v1"
HANDOFF_PROMPT_LABEL = f"handoff-{HANDOFF_PROMPT_VERSION}"  # stored as findings.prompt_version

# Sprint 2 (US-05): one section per category in prompts/<category>_v1.txt, composed into the v2
# system prompts — the pair prompt holds the three pair categories, the single prompt the two
# single-requirement ones. v1 prompts stay unchanged so earlier benchmark runs are reproducible.
PAIR_SECTIONS = ("conflict", "duplicate", "dependent")
SINGLE_SECTIONS = ("ambiguous", "incomplete")
SECTION_VERSION = "v1"
# Which version of the per-category sections each single-requirement prompt version composes.
# v4 (measured before it is switched on): a checkable state is not vague; one item of a known kind is
# a design choice, not a missing fact.
SINGLE_SECTION_VERSIONS = {"v1": "v1", "v2": "v1", "v3": "v2", "v4": "v3"}
LINT_CATALOGUE = Path(__file__).parents[1] / "lint" / "catalogue.json"
MAX_PATTERN_MATCHES = 8


@cache
def load_prompt(name: str, version: str = PROMPT_VERSION) -> Template:
    """Read ``prompts/<name>_<version>.md``, e.g. ``load_prompt("pair_system")``."""
    kind, _, part = name.rpartition("_")
    path = PROMPTS_DIR / f"{kind}_{version}_{part}.md"
    if not path.is_file():
        raise FileNotFoundError(f"No prompt {name!r} for version {version!r} (looked for {path})")
    return Template(path.read_text(encoding="utf-8"))


@cache
def category_guidance(
    sections: tuple[str, ...],
    version: str = SECTION_VERSION,
    overrides: tuple[tuple[str, str], ...] = (),
) -> str:
    """The category sections of a system prompt, in order (``prompts/<name>_<version>.txt``);
    ``overrides`` gives single sections another version, e.g. ``(("dependent", "v2"),)``."""
    parts = []
    by_section = dict(overrides)
    for name in sections:
        path = PROMPTS_DIR / f"{name}_{by_section.get(name, version)}.txt"
        if not path.is_file():
            raise FileNotFoundError(f"No category prompt {name!r} for version {version!r}")
        parts.append(path.read_text(encoding="utf-8").strip())
    return "# Categories\n\n" + "\n\n".join(parts)


@cache
def _lint_patterns() -> tuple[tuple[re.Pattern[str], str], ...]:
    entries = json.loads(LINT_CATALOGUE.read_text(encoding="utf-8"))["entries"]
    return tuple(
        (re.compile(entry["pattern"], re.IGNORECASE), entry["message"])
        for entry in entries
        if entry.get("category") == "vague"
    )


def pattern_matches(text: str) -> list[tuple[str, str]]:
    """Wording that matched the lint catalogue's vague-word patterns (DR-07), as
    ``(term as written, why it is flagged)``. A hint for the model, never a verdict."""
    found: list[tuple[str, str]] = []
    for pattern, message in _lint_patterns():
        for match in pattern.finditer(text):
            if all(match.group(0).lower() != term.lower() for term, _ in found):
                found.append((match.group(0), message))
    return found[:MAX_PATTERN_MATCHES]


def _pattern_block(text: str) -> str:
    matches = pattern_matches(text)
    if not matches:
        return ""
    lines = "\n".join(f'"{_as_data(term)}" — {_as_data(message)}' for term, message in matches)
    return f"<pattern_matches>\n{lines}\n</pattern_matches>\n\n"


def _schema_json(model: type[BaseModel]) -> str:
    return json.dumps(model.model_json_schema(), indent=2)


def _as_data(value: str) -> str:
    """Escape requirement text so it can't close the ``<requirement>`` tag it sits in.

    Without this, a requirement containing ``</requirement>`` followed by instructions
    could break out of the data section of the prompt (prompt injection).
    """
    return html.escape(value, quote=True)


def _pack(context_pack: str) -> str:
    # Already escaped by ContextPackBuilder; a blank line separates it from the task line.
    return f"{context_pack}\n\n" if context_pack else ""


def build_pair_messages(
    a: RequirementInput,
    b: RequirementInput,
    version: str | None = None,
    *,
    context_pack: str = "",
) -> tuple[str, str]:
    """``context_pack`` is the rendered ``<project_context>`` block (``ContextPack.text``), or "".
    ``version`` defaults to :data:`PROMPT_VERSION`."""
    version = version or PROMPT_VERSION
    system = load_prompt("pair_system", version).substitute(
        output_schema=_schema_json(PairClassificationOutput),
        category_guidance=category_guidance(
            PAIR_SECTIONS, SECTION_VERSION, PAIR_SECTION_OVERRIDES.get(version, ())
        ),
    )
    user = load_prompt("pair_user", version).substitute(
        context_pack=_pack(context_pack),
        a_id=_as_data(a.id),
        a_text=_as_data(a.text),
        b_id=_as_data(b.id),
        b_text=_as_data(b.text),
    )
    return system, user


def build_handoff_messages(
    consumer: RequirementInput,
    producer: RequirementInput,
    hint: str,
    *,
    context_pack: str = "",
    version: str | None = None,
) -> tuple[str, str]:
    """Does ``consumer`` (A) use what ``producer`` (B) establishes? ``hint`` names the matched
    thing (``app.embeddings.handoff``); it is data, escaped like the requirements."""
    version = version or HANDOFF_PROMPT_VERSION
    system = load_prompt("handoff_system", version).substitute(
        output_schema=_schema_json(HandoffVerification)
    )
    user = load_prompt("handoff_user", version).substitute(
        context_pack=_pack(context_pack),
        a_id=_as_data(consumer.id),
        a_text=_as_data(consumer.text),
        b_id=_as_data(producer.id),
        b_text=_as_data(producer.text),
        hint=_as_data(hint),
    )
    return system, user


def build_group_messages(
    anchor: RequirementInput,
    others: list[RequirementInput],
    *,
    context_pack: str = "",
    note: str = "",
    version: str | None = None,
) -> tuple[str, str]:
    """One focus requirement (A) against every requirement in ``others`` (each a B), for one
    call. ``note`` is appended when a reply is re-asked (what was wrong, which IDs are left).
    ``version`` defaults to :data:`GROUP_PROMPT_VERSION`."""
    version = version or GROUP_PROMPT_VERSION
    pair_version = GROUP_PAIR_SECTIONS[version]
    system = load_prompt("group_system", version).substitute(
        output_schema=_schema_json(GroupClassificationOutput),
        category_guidance=category_guidance(
            PAIR_SECTIONS, SECTION_VERSION, PAIR_SECTION_OVERRIDES.get(pair_version, ())
        ),
    )
    listed = "\n\n".join(
        f'<requirement label="B" id="{_as_data(other.id)}">\n{_as_data(other.text)}\n</requirement>'
        for other in others
    )
    user = load_prompt("group_user", version).substitute(
        context_pack=_pack(context_pack),
        count=len(others),
        a_id=_as_data(anchor.id),
        a_text=_as_data(anchor.text),
        listed=listed,
        note=f"\n{note}\n" if note else "",
    )
    return system, user


def build_single_messages(
    requirement: RequirementInput,
    version: str | None = None,
    *,
    context_pack: str = "",
) -> tuple[str, str]:
    """``version`` defaults to :data:`SINGLE_PROMPT_VERSION`."""
    version = version or SINGLE_PROMPT_VERSION
    system = load_prompt("single_system", version).substitute(
        output_schema=_schema_json(SingleClassificationOutput),
        category_guidance=category_guidance(
            SINGLE_SECTIONS, SINGLE_SECTION_VERSIONS.get(version, SECTION_VERSION)
        ),
    )
    user = load_prompt("single_user", version).substitute(
        context_pack=_pack(context_pack),
        pattern_matches=_pattern_block(requirement.text),
        req_id=_as_data(requirement.id),
        req_text=_as_data(requirement.text),
    )
    return system, user
