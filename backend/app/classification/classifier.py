"""Classifier (Keval — US-05, US-07).

Takes a candidate pair (or one requirement), builds the prompt with the project context pack and
the per-category sections (``prompts/<category>_v1.txt``), calls
:class:`~app.classification.llm_client.LLMClient` and returns the validated output — one of the
five categories or ``None`` (no issue). An invalid reply is re-asked up to ``LLM_OUTPUT_RETRIES``
times (3) before :class:`~app.classification.llm_client.LLMOutputError`.

The same calls serve a whole document (``app.classification.tasks``) and, from Sprint 3, one
requirement against the baseline (US-31) and a proposed change (US-34): only the candidates differ.

**One vs many** (:meth:`Classifier.classify_against`, NFR-28): the pairs that share a requirement
are asked in one call — that requirement against all the others — so a posted requirement, a
pre-flight or a change-request probe costs one pair call instead of one per neighbour, and a
document run about one per requirement instead of one per pair. Free-tier rate limits count
requests, so this is what keeps analysis inside them.

Pure with respect to the database: callers load the requirements and the pack and decide what to
store (``app.classification.tasks`` for document analysis; the live analyzer in Sprint 3).
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

from pydantic import ValidationError

from app.classification.budget import BudgetExceededError
from app.classification.context_pack import ContextPack
from app.classification.llm_client import (
    LLMClient,
    LLMError,
    LLMOutputError,
)
from app.classification.prompting import (
    build_group_messages,
    build_handoff_messages,
    build_pair_messages,
    build_single_messages,
)
from app.classification.schemas import (
    GroupPairResult,
    GroupReply,
    HandoffVerification,
    PairClassificationOutput,
    RequirementInput,
    SingleClassificationOutput,
)
from app.core.config import get_settings
from app.models import Requirement

EMPTY_PACK = ContextPack(context_version=None, text="")
HANDOFF_MIN_CONFIDENCE = 0.70  # the prompt asks for "uses: false" below this; enforced here too
MAX_PROBLEMS = 5  # validation problems quoted back in a re-ask


@dataclass
class GroupOutcome:
    """The verdicts of :meth:`Classifier.classify_against`, by position in ``others``.

    ``unanswered`` still has no valid verdict: because the re-asks ran out (``stopped`` is
    ``None``: invalid output), or because a re-ask could not be made (``stopped`` says why)."""

    results: dict[int, PairClassificationOutput] = field(default_factory=dict)
    unanswered: list[int] = field(default_factory=list)
    stopped: LLMError | BudgetExceededError | None = None


def _unique_labels(anchor: str, labels: list[str]) -> list[str]:
    """The labels the model sees: two requirements can share a printed ID (two documents both
    with a REQ-001), and a verdict must map back to exactly one of them."""
    taken = {anchor}
    unique: list[str] = []
    for label in labels:
        candidate, n = label, 2
        while candidate in taken:
            candidate, n = f"{label} ({n})", n + 1
        taken.add(candidate)
        unique.append(candidate)
    return unique


def _short(error: Exception) -> str:
    return str(error).splitlines()[0][:200] if str(error) else type(error).__name__


def _explain(error: ValidationError) -> str:
    """What to fix, for a re-ask: the field and the rule (the first line of a Pydantic error only
    says how many errors there were). Never echoes the submitted values."""
    parts = [
        f"{'.'.join(str(p) for p in item['loc']) or 'verdict'}: {item['msg']}"
        for item in error.errors(include_url=False, include_input=False)[:2]
    ]
    return "; ".join(parts)[:200]


def gate_dependent(
    output: PairClassificationOutput, similarity: float, threshold: float
) -> PairClassificationOutput:
    """ADR-35: a Dependent verdict stands only on a pair the similarity signal selected
    (cosine ≥ the project's ``similarity_threshold``); on a pair only the nearest or lexical
    signals reached it becomes None.

    Those signals exist to reach conflicts and duplicates worded differently, and they do: on
    benchmark v2 (dev) the classifier found 7 conflicts below 0.70 similarity. Its Dependent
    verdicts there were 0 right in 7 (group v3) and 1 in 7 (group v2): a dependency on a pair that
    barely shares a topic is the model over-reaching (eval/reports/accuracy_hybrid.md)."""
    if output.category != "Dependent" or similarity >= threshold:
        return output
    return output.model_copy(update={"category": "None", "dependency_direction": None})


def handoff_dependency(
    verdict: HandoffVerification, *, consumer_is_a: bool
) -> PairClassificationOutput | None:
    """A confirmed hand-off as a pair verdict oriented A = the pair's first requirement: Dependent,
    with the consumer depending on the producer. ``None`` unless the check said ``uses`` with at
    least :data:`HANDOFF_MIN_CONFIDENCE`."""
    if not verdict.uses or verdict.confidence < HANDOFF_MIN_CONFIDENCE:
        return None
    return PairClassificationOutput(
        category="Dependent",
        dependency_direction="A_depends_on_B" if consumer_is_a else "B_depends_on_A",
        confidence=verdict.confidence,
        rationale=verdict.rationale,
        evidence=verdict.evidence,
    )


def as_input(requirement: Requirement) -> RequirementInput:
    """The requirement as the model sees it: its printed ID, or a short stable stand-in."""
    label = requirement.source_req_id or f"item-{str(requirement.id)[:8]}"
    return RequirementInput(id=label, text=requirement.body)


class Classifier:
    def __init__(
        self,
        llm: LLMClient,
        *,
        retries: int | None = None,
        single_version: str | None = None,
        pair_version: str | None = None,
        group_version: str | None = None,
    ) -> None:
        """``single_version``, ``pair_version`` and ``group_version`` pick prompt versions (the
        benchmark compares them); by default ``SINGLE_PROMPT_VERSION``, ``PROMPT_VERSION`` and
        ``GROUP_PROMPT_VERSION``."""
        self._llm = llm
        self._retries = get_settings().llm_output_retries if retries is None else retries
        self._single_version = single_version
        self._pair_version = pair_version
        self._group_version = group_version

    def classify_pair(
        self,
        a: RequirementInput,
        b: RequirementInput,
        *,
        pack: ContextPack = EMPTY_PACK,
        project_id: uuid.UUID | None = None,
    ) -> PairClassificationOutput:
        system, user = build_pair_messages(a, b, self._pair_version, context_pack=pack.text)
        return self._llm.complete_json(
            system, user, PairClassificationOutput, project_id=project_id, retries=self._retries
        )

    def classify_against(
        self,
        anchor: RequirementInput,
        others: Sequence[RequirementInput],
        *,
        pack: ContextPack = EMPTY_PACK,
        project_id: uuid.UUID | None = None,
    ) -> GroupOutcome:
        """``anchor`` against every requirement in ``others``: one call instead of one per pair.

        Verdicts are oriented A = ``anchor``, B = the other one, and keyed by the position in
        ``others``. Each verdict is validated on its own; a re-ask (up to ``retries`` times) lists
        only the requirements still without a valid one. A group of one is a pair and uses the
        measured pair prompt.

        A failure of the *first* call raises, as :meth:`classify_pair` does (budget, refusal,
        provider unavailable): nothing was answered. A failure of a re-ask stops there and is
        returned in :attr:`GroupOutcome.stopped`, so the verdicts already paid for are kept."""
        if not others:
            return GroupOutcome()
        if len(others) == 1:
            try:
                return GroupOutcome(
                    results={
                        0: self.classify_pair(anchor, others[0], pack=pack, project_id=project_id)
                    }
                )
            except LLMOutputError:
                return GroupOutcome(unanswered=[0])
        labels = _unique_labels(anchor.id, [other.id for other in others])
        index_of = {label: i for i, label in enumerate(labels)}
        outcome = GroupOutcome(unanswered=list(range(len(others))))
        note = ""
        for attempt in range(self._retries + 1):
            listed = [
                RequirementInput(id=labels[i], text=others[i].text) for i in outcome.unanswered
            ]
            system, user = build_group_messages(
                anchor, listed, context_pack=pack.text, note=note, version=self._group_version
            )
            try:
                reply = self._llm.complete_json(
                    system, user, GroupReply, project_id=project_id, retries=0
                )
            except LLMOutputError as error:
                note = f"Your previous reply was not valid JSON for the schema: {_short(error)}"
                continue
            except (BudgetExceededError, LLMError) as error:  # refused, unavailable, rejected
                if attempt == 0:
                    raise
                outcome.stopped = error
                return outcome
            problems = self._take_verdicts(reply, index_of, outcome)
            if not outcome.unanswered:
                return outcome
            missing = ", ".join(labels[i] for i in outcome.unanswered)
            note = (
                "Your previous reply did not give a valid verdict for every listed requirement"
                + (f" ({'; '.join(problems)})" if problems else "")
                + f". Reply again with verdicts for only these requirements: {missing}."
            )
        return outcome

    @staticmethod
    def _take_verdicts(
        reply: GroupReply, index_of: dict[str, int], outcome: GroupOutcome
    ) -> list[str]:
        """Move every valid verdict for a still-unanswered requirement into ``outcome``; return
        what was wrong with the others (IDs and validation errors only, never requirement text)."""
        problems: list[str] = []
        for raw in reply.results:
            label = raw.get("id") if isinstance(raw, dict) else None
            index = index_of.get(label.strip()) if isinstance(label, str) else None
            if index is None or index not in outcome.unanswered:
                problems.append(f"unexpected verdict id {str(label)[:40]!r}")
                continue
            try:
                verdict = GroupPairResult.model_validate(raw)
            except ValidationError as error:
                problems.append(f"{label}: {_explain(error)}")
                continue
            outcome.results[index] = PairClassificationOutput.model_validate(
                verdict.model_dump(exclude={"id"})
            )
            outcome.unanswered.remove(index)
        return problems[:MAX_PROBLEMS]

    def verify_handoff(
        self,
        consumer: RequirementInput,
        producer: RequirementInput,
        hint: str,
        *,
        pack: ContextPack = EMPTY_PACK,
        project_id: uuid.UUID | None = None,
    ) -> HandoffVerification:
        """Does ``consumer`` use what ``producer`` establishes (``app.embeddings.handoff``)? One
        directed call, asked only for a pair the classifier called None."""
        system, user = build_handoff_messages(consumer, producer, hint, context_pack=pack.text)
        return self._llm.complete_json(
            system, user, HandoffVerification, project_id=project_id, retries=self._retries
        )

    def classify_single(
        self,
        requirement: RequirementInput,
        *,
        pack: ContextPack = EMPTY_PACK,
        project_id: uuid.UUID | None = None,
    ) -> SingleClassificationOutput:
        system, user = build_single_messages(
            requirement, self._single_version, context_pack=pack.text
        )
        return self._llm.complete_json(
            system, user, SingleClassificationOutput, project_id=project_id, retries=self._retries
        )
