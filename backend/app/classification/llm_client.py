"""The one place that talks to the LLM provider (Keval — US-05, US-60, NFR-38).

Everything that needs a model — the classifier, the brief drafter, later clarification questions
and suggestions — goes through :class:`LLMClient`, so timeouts, retries, the budget and output
validation are handled once:

* **Transport** (:class:`LLMTransport`) sends ``(system, user)`` and returns the reply text.
  :class:`AnthropicTransport` uses the official SDK; tests use :class:`FakeTransport`.
* **Timeout and transport retries** (429, 5xx, network) are the SDK's, configured from settings.
* **Budget**: every call first asks the :class:`~app.classification.budget.BudgetGuard`.
* **Validation**: :meth:`LLMClient.complete_json` parses the reply into a Pydantic model (the
  same model whose JSON Schema the prompt embeds). An invalid reply is re-asked once with the
  validation error; a second failure raises :class:`LLMOutputError` — nothing unvalidated is
  ever stored (FR-15).
* **Refusals** (``stop_reason == "refusal"`` after the server-side fallback) raise
  :class:`LLMRefusedError` and are not retried.

Requirement text reaches the model only inside the delimited data sections built by
``app.classification.prompting``; this module never builds prompts itself.
"""

import json
import logging
import re
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.classification.budget import BudgetExceededError, BudgetGuard, UnlimitedBudget
from app.core.config import Effort, get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

MAX_OUTPUT_TOKENS = 2048  # classifier replies are a few hundred tokens; drafts a little more
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


class LLMError(Exception):
    """Base class: the AI layer failed, but the caller's session must carry on (FR-15)."""


class LLMUnavailableError(LLMError):
    """No usable provider (not configured, or it kept failing after the SDK's retries)."""


class LLMRefusedError(LLMError):
    """The model declined the request (after any server-side fallback)."""


class LLMOutputError(LLMError):
    """The reply did not validate against the expected schema, even after one re-ask."""


class LLMTransport(Protocol):
    def send(self, system: str, user: str) -> str:
        """Return the model's text reply. Raise :class:`LLMError` subclasses on failure."""
        ...


def model_label(transport: object) -> str:
    """``"<provider>/<model>"`` of the transport that answered last — stored with every AI result
    (ADR-31: record the provider and model)."""
    return str(getattr(transport, "label", type(transport).__name__))


class GeminiTransport:
    """Google Gemini through the official ``google-genai`` SDK (ADR-31 primary)."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-2.5-flash",
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
    ) -> None:
        from google import genai
        from google.genai import types

        self._genai = genai
        self._types = types
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._timeout_seconds = timeout_seconds
        self.label = f"gemini/{model}"

    def send(self, system: str, user: str) -> str:
        from google.genai import errors

        config = self._types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=MAX_OUTPUT_TOKENS,
        )
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=user,
                config=config,
            )
        except errors.ClientError as exc:
            msg = str(exc)
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                raise LLMUnavailableError("Gemini rate limit exceeded") from exc
            raise LLMError(f"Gemini client error: {exc}") from exc
        except errors.ServerError as exc:
            raise LLMUnavailableError("Gemini server is unavailable") from exc
        except Exception as exc:
            raise LLMUnavailableError(f"Gemini transport error: {exc}") from exc

        if hasattr(response, "candidates") and response.candidates:
            candidate = response.candidates[0]
            finish_reason = getattr(candidate, "finish_reason", None)
            if finish_reason and str(finish_reason).upper() in (
                "SAFETY",
                "RECITATION",
                "BLOCKLIST",
                "PROHIBITED_CONTENT",
            ):
                raise LLMRefusedError(f"Gemini declined to answer: {finish_reason}")
        if response.text is None:
            raise LLMRefusedError("Gemini returned an empty reply")
        return response.text


class GroqTransport:
    """Groq through the official ``groq`` SDK (ADR-31 backup)."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "llama-3.3-70b-versatile",
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
    ) -> None:
        import groq

        self._groq = groq
        self._client = groq.Groq(
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=max_retries,
        )
        self._model = model
        self.label = f"groq/{model}"

    def send(self, system: str, user: str) -> str:
        errors = self._groq
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                max_tokens=MAX_OUTPUT_TOKENS,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
        except (
            errors.AuthenticationError,
            errors.PermissionDeniedError,
            errors.NotFoundError,
        ) as exc:
            raise LLMError(f"Groq rejected credentials or model: {exc}") from exc
        except errors.BadRequestError as exc:
            raise LLMError(f"Groq request invalid: {exc.message}") from exc
        except (
            errors.RateLimitError,
            errors.APIStatusError,
            errors.APIConnectionError,
            errors.APITimeoutError,
        ) as exc:
            raise LLMUnavailableError("Groq is unavailable") from exc

        choice = response.choices[0]
        if getattr(choice, "finish_reason", None) == "refusal":
            raise LLMRefusedError("Groq declined to answer")
        return choice.message.content or ""


class AnthropicTransport:
    """Claude through the official ``anthropic`` SDK."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        effort: Effort,
        timeout_seconds: float,
        max_retries: int,
    ) -> None:
        import anthropic  # imported lazily: only workers that call the model need it

        self._anthropic = anthropic
        self._client = anthropic.Anthropic(
            api_key=api_key, timeout=timeout_seconds, max_retries=max_retries
        )
        self._model = model
        self._effort = effort

    def send(self, system: str, user: str) -> str:
        errors = self._anthropic
        try:
            response = self._client.beta.messages.create(
                model=self._model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": self._effort},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except (
            errors.AuthenticationError,
            errors.PermissionDeniedError,
            errors.NotFoundError,
        ) as exc:
            raise LLMError(f"The LLM provider rejected credentials or model: {exc}") from exc
        except errors.BadRequestError as exc:
            raise LLMError(f"The LLM request was invalid: {exc.message}") from exc
        except (errors.RateLimitError, errors.APIStatusError, errors.APIConnectionError) as exc:
            raise LLMUnavailableError("The LLM provider is unavailable") from exc

        if response.stop_reason == "refusal":
            raise LLMRefusedError("The model declined to answer")
        return "".join(block.text for block in response.content if block.type == "text")


class FallbackTransport:
    """Tries the primary transport and switches to backup only on LLMUnavailableError (ADR-31 §2)."""

    def __init__(self, primary: LLMTransport, backup: LLMTransport | None = None) -> None:
        self.primary = primary
        self.backup = backup
        # The client is cached per process and shared by worker threads: who answered is kept per
        # thread, so a reply is never stored with the label another thread's call just set.
        self._answered = threading.local()

    @property
    def label(self) -> str:
        """Who answered this thread's last call (ADR-31: record the provider and model)."""
        return str(getattr(self._answered, "label", model_label(self.primary)))

    def send(self, system: str, user: str) -> str:
        try:
            reply = self.primary.send(system, user)
            self._answered.label = model_label(self.primary)
            return reply
        except LLMUnavailableError as exc:
            if self.backup is None:
                raise
            logger.warning("Primary LLM unavailable (%s), falling back to backup transport", exc)
            reply = self.backup.send(system, user)
            self._answered.label = model_label(self.backup)
            return reply


@dataclass
class FakeTransport:
    """Scripted replies for tests: returns ``replies`` in order and records every prompt."""

    replies: list[str]
    calls: list[tuple[str, str]] = field(default_factory=list)
    label: str = "fake/test"

    def send(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        if not self.replies:
            raise LLMUnavailableError("FakeTransport has no more replies")
        return self.replies.pop(0)


UsageSink = Callable[[uuid.UUID | None, str, str, int, int], None]


def estimate(text: str) -> int:
    """About four characters per token; the transports return text only."""
    return max(1, len(text) // 4) if text else 0


class LLMClient:
    def __init__(
        self,
        transport: LLMTransport,
        budget: BudgetGuard | None = None,
        usage: UsageSink | None = None,
    ) -> None:
        self._transport = transport
        self._budget = budget or UnlimitedBudget()
        self._usage = usage
        self.calls = 0  # requests sent, for analysis-run accounting (llm_calls)

    @property
    def model(self) -> str:
        """``"<provider>/<model>"`` that answered this thread's last call (e.g.
        ``gemini/gemini-2.5-flash``, or ``groq/…`` after a fall-over)."""
        return model_label(self._transport)

    def complete_text(self, system: str, user: str, *, project_id: uuid.UUID | None = None) -> str:
        """A plain-text reply (the brief drafter validates its own JSON)."""
        try:
            self._budget.reserve(project_id)
        except BudgetExceededError:
            self._note(project_id, "blocked", 0, 0)
            raise
        self.calls += 1
        try:
            reply = self._transport.send(system, user)
        except Exception:
            self._note(project_id, "failed", estimate(system + user), 0)
            raise
        self._note(project_id, "ok", estimate(system + user), estimate(reply))
        return reply

    def _note(
        self, project_id: uuid.UUID | None, status: str, tokens_in: int, tokens_out: int
    ) -> None:
        if self._usage is not None:
            self._usage(project_id, self.model, status, tokens_in, tokens_out)

    def complete_json(
        self,
        system: str,
        user: str,
        output: type[T],
        *,
        project_id: uuid.UUID | None = None,
        retries: int = 1,
    ) -> T:
        """A reply validated into ``output``. An invalid reply is re-asked with the validation
        error, up to ``retries`` times (the classifier uses 3, US-05); after that
        :class:`LLMOutputError`."""
        prompt = user
        while True:
            reply = self.complete_text(system, prompt, project_id=project_id)
            try:
                return _parse(reply, output)
            except (ValueError, ValidationError) as error:
                if retries <= 0:
                    raise LLMOutputError(f"Invalid model output: {_short(error)}") from error
                retries -= 1
                logger.info("LLM reply did not validate (%s); asking again", type(error).__name__)
                prompt = (
                    f"{user}\n\nYour previous reply was not valid: {_short(error)}\n"
                    "Reply again with only the JSON object that matches the schema."
                )

    def as_draft_llm(self, project_id: uuid.UUID | None = None) -> Callable[[str, str], str]:
        """The ``(system, user) -> text`` callable ``app.context.drafter.BriefDrafter`` takes."""
        return lambda system, user: self.complete_text(system, user, project_id=project_id)


def _parse(reply: str, output: type[T]) -> T:
    text = _FENCE.sub("", reply.strip()).strip()
    data: Any = json.loads(text)
    return output.model_validate(data)


def _short(error: Exception) -> str:
    return str(error).splitlines()[0][:300] if str(error) else type(error).__name__


@lru_cache
def get_llm_client() -> LLMClient | None:
    """The configured client, or ``None`` when no API key is set (rules-only mode)."""
    settings = get_settings()

    gemini_key = settings.gemini_api_key or settings.llm_api_key
    gemini_key_val = gemini_key.get_secret_value() if gemini_key else ""

    groq_key = settings.groq_api_key or (
        settings.llm_api_key if settings.llm_provider == "groq" else None
    )
    groq_key_val = groq_key.get_secret_value() if groq_key else ""

    primary: LLMTransport | None = None
    backup: LLMTransport | None = None

    if settings.llm_provider == "gemini":
        if gemini_key_val:
            primary = GeminiTransport(
                api_key=gemini_key_val,
                model=settings.gemini_model,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )
        elif groq_key_val:
            # ADR-31 §3: No Gemini key configured, Groq key present -> Groq used as only provider
            primary = GroqTransport(
                api_key=groq_key_val,
                model=settings.groq_model,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )
        if (
            groq_key_val
            and primary is not None
            and not isinstance(primary, GroqTransport)
            and settings.llm_fallback_provider == "groq"
        ):
            backup = GroqTransport(
                api_key=groq_key_val,
                model=settings.groq_model,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )
    elif settings.llm_provider == "groq":
        if groq_key_val:
            primary = GroqTransport(
                api_key=groq_key_val,
                model=settings.groq_model,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )
    elif settings.llm_provider == "anthropic":
        anthropic_key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else ""
        if anthropic_key:
            primary = AnthropicTransport(
                api_key=anthropic_key,
                model=settings.llm_model,
                effort=settings.llm_effort,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )

    if primary is None:
        return None

    transport: LLMTransport = FallbackTransport(primary, backup) if backup is not None else primary
    from app.classification.budget import get_budget_guard
    from app.services.llm_usage import record

    return LLMClient(transport, get_budget_guard(), record)
