"""The real provider transports (ADR-31) against stubbed SDK clients — no network, no key."""

import threading
from types import SimpleNamespace
from typing import Any

import pytest
from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from app.classification import llm_client
from app.classification.llm_client import (
    DEFAULT_THINKING_HEADROOM,
    MAX_OUTPUT_TOKENS,
    FakeTransport,
    FallbackTransport,
    GeminiTransport,
    GroqTransport,
    LLMClient,
    LLMError,
    LLMOutputError,
    LLMRefusedError,
    LLMUnavailableError,
)
from app.classification.schemas import PairClassificationOutput
from app.core.config import Settings

VALID = '{"category": "None", "confidence": 0.9, "rationale": "Compatible."}'


def gemini_reply(text: str | None, finish: types.FinishReason = types.FinishReason.STOP) -> Any:
    parts = [types.Part(text=text)] if text is not None else []
    return types.GenerateContentResponse(
        candidates=[types.Candidate(finish_reason=finish, content=types.Content(parts=parts))]
    )


class StubGemini:
    """Stands in for ``genai.Client``: records how it was built and every request."""

    built: dict[str, Any] = {}

    def __init__(self, **kwargs: Any) -> None:
        StubGemini.built = kwargs
        self.requests: list[dict[str, Any]] = []
        self.outcome: Any = gemini_reply(VALID)
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, **kwargs: Any) -> Any:
        self.requests.append(kwargs)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


@pytest.fixture
def gemini(monkeypatch: pytest.MonkeyPatch) -> tuple[GeminiTransport, StubGemini]:
    monkeypatch.setattr(genai, "Client", StubGemini)
    transport = GeminiTransport(api_key="k", timeout_seconds=12.5, max_retries=3)
    stub = transport._client  # noqa: SLF001
    assert isinstance(stub, StubGemini)
    return transport, stub


class TestGemini:
    def test_the_sdk_gets_v1beta_and_the_configured_timeout_and_retries(
        self, gemini: tuple[GeminiTransport, StubGemini]
    ) -> None:
        options = StubGemini.built["http_options"]
        # v1 refuses system instructions, thinking settings and JSON mode (400 on every call)
        assert options.api_version == "v1beta"
        assert options.timeout == 12_500  # milliseconds
        assert options.retry_options.attempts == 4  # the first try plus LLM_MAX_RETRIES
        assert 503 in options.retry_options.http_status_codes
        # a rate limit falls over to Groq at once (ADR-31) instead of backing off for nothing
        assert 429 not in options.retry_options.http_status_codes

    def test_thinking_has_its_own_budget_on_top_of_the_answer(
        self, gemini: tuple[GeminiTransport, StubGemini]
    ) -> None:
        transport, stub = gemini
        transport.send("system", "user")
        config = stub.requests[0]["config"]
        assert config.thinking_config.thinking_budget == 1024  # LLM_EFFORT=low
        assert config.max_output_tokens == MAX_OUTPUT_TOKENS + 1024
        assert config.system_instruction == "system"
        assert stub.requests[0]["contents"] == "user"

    def test_a_model_without_a_thinking_budget_still_gets_headroom(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(genai, "Client", StubGemini)
        transport = GeminiTransport(api_key="k", model="gemini-3-flash")
        transport.send("system", "user")
        config = transport._client.requests[0]["config"]  # noqa: SLF001
        assert config.thinking_config is None
        assert config.max_output_tokens == MAX_OUTPUT_TOKENS + DEFAULT_THINKING_HEADROOM

    def test_json_mode_only_when_asked(self, gemini: tuple[GeminiTransport, StubGemini]) -> None:
        transport, stub = gemini
        transport.send("s", "u")
        transport.send_json("s", "u")
        assert stub.requests[0]["config"].response_mime_type is None
        assert stub.requests[1]["config"].response_mime_type == "application/json"

    def test_a_reply_cut_off_by_the_token_limit_is_an_output_error_not_a_refusal(
        self, gemini: tuple[GeminiTransport, StubGemini]
    ) -> None:
        transport, stub = gemini
        stub.outcome = gemini_reply(None, types.FinishReason.MAX_TOKENS)
        with pytest.raises(LLMOutputError, match="MAX_TOKENS"):
            transport.send("s", "u")

    @pytest.mark.parametrize(
        "reason", [types.FinishReason.SAFETY, types.FinishReason.PROHIBITED_CONTENT]
    )
    def test_a_safety_stop_is_a_refusal(
        self, gemini: tuple[GeminiTransport, StubGemini], reason: types.FinishReason
    ) -> None:
        transport, stub = gemini
        stub.outcome = gemini_reply(None, reason)
        with pytest.raises(LLMRefusedError):
            transport.send("s", "u")

    def test_a_blocked_prompt_is_a_refusal(
        self, gemini: tuple[GeminiTransport, StubGemini]
    ) -> None:
        transport, stub = gemini
        stub.outcome = types.GenerateContentResponse(
            prompt_feedback=types.GenerateContentResponsePromptFeedback(
                block_reason=types.BlockedReason.SAFETY
            )
        )
        with pytest.raises(LLMRefusedError, match="SAFETY"):
            transport.send("s", "u")

    @pytest.mark.parametrize(
        "error",
        [
            errors.ClientError(429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}}),
            errors.ServerError(503, {"error": {"code": 503, "status": "UNAVAILABLE"}}),
            TimeoutError("read timed out"),
        ],
    )
    def test_rate_limits_outages_and_timeouts_mean_unavailable(
        self, gemini: tuple[GeminiTransport, StubGemini], error: Exception
    ) -> None:
        transport, stub = gemini
        stub.outcome = error
        with pytest.raises(LLMUnavailableError):
            transport.send("s", "u")

    def test_a_bad_request_is_not_a_reason_to_fail_over(
        self, gemini: tuple[GeminiTransport, StubGemini]
    ) -> None:
        transport, stub = gemini
        stub.outcome = errors.ClientError(400, {"error": {"code": 400, "status": "INVALID"}})
        with pytest.raises(LLMError) as raised:
            transport.send("s", "u")
        assert not isinstance(raised.value, LLMUnavailableError)


class StubGroq:
    def __init__(self, **kwargs: Any) -> None:
        self.built = kwargs
        self.requests: list[dict[str, Any]] = []
        self.content: str | None = VALID
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any) -> Any:
        self.requests.append(kwargs)
        message = SimpleNamespace(content=self.content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")])


class TestGroq:
    @pytest.fixture
    def groq(self, monkeypatch: pytest.MonkeyPatch) -> tuple[GroqTransport, StubGroq]:
        import groq as groq_sdk

        monkeypatch.setattr(groq_sdk, "Groq", StubGroq)
        transport = GroqTransport(api_key="k", timeout_seconds=9, max_retries=1)
        stub = transport._client  # noqa: SLF001
        assert isinstance(stub, StubGroq)
        return transport, stub

    def test_json_mode_only_when_asked(self, groq: tuple[GroqTransport, StubGroq]) -> None:
        transport, stub = groq
        transport.send("s", "u")
        transport.send_json("s", "u")
        assert "response_format" not in stub.requests[0]
        assert stub.requests[1]["response_format"] == {"type": "json_object"}
        assert stub.built["timeout"] == 9 and stub.built["max_retries"] == 1

    def test_an_empty_reply_is_an_output_error(self, groq: tuple[GroqTransport, StubGroq]) -> None:
        transport, stub = groq
        stub.content = ""
        with pytest.raises(LLMOutputError):
            transport.send("s", "u")


class JSONFake(FakeTransport):
    """A fake that also has the JSON-mode entry point, recording which one was used."""

    def __init__(self, replies: list[str]) -> None:
        super().__init__(replies)
        self.json_calls = 0

    def send_json(self, system: str, user: str) -> str:
        self.json_calls += 1
        return self.send(system, user)


class TestClientAndFallback:
    def test_structured_calls_use_json_mode_and_plain_ones_do_not(self) -> None:
        transport = JSONFake([VALID, "a free-text draft"])
        client = LLMClient(transport)
        client.complete_json("s", "u", PairClassificationOutput)
        client.complete_text("s", "u")
        assert transport.json_calls == 1 and len(transport.calls) == 2

    def test_json_mode_survives_the_fall_over(self) -> None:
        class Down:
            label = "gemini/x"

            def send(self, system: str, user: str) -> str:
                raise LLMUnavailableError("down")

            def send_json(self, system: str, user: str) -> str:
                raise LLMUnavailableError("down")

        backup = JSONFake([VALID])
        backup.label = "groq/y"
        client = LLMClient(FallbackTransport(Down(), backup))
        client.complete_json("s", "u", PairClassificationOutput)
        assert backup.json_calls == 1
        assert client.model == "groq/y"

    def test_provenance_is_per_thread(self) -> None:
        """One request's fall-over must not relabel another thread's Gemini answer (ADR-31)."""
        primary_ok = threading.Event()
        relabelled = threading.Event()

        class Primary:
            label = "gemini/x"

            def send(self, system: str, user: str) -> str:
                if user == "fails":
                    raise LLMUnavailableError("down")
                return VALID

        backup = FakeTransport([VALID], label="groq/y")
        transport = FallbackTransport(Primary(), backup)
        seen: dict[str, str] = {}

        def answered_by_gemini() -> None:
            transport.send("s", "ok")
            primary_ok.set()
            relabelled.wait(timeout=5)
            seen["gemini thread"] = transport.label

        thread = threading.Thread(target=answered_by_gemini)
        thread.start()
        primary_ok.wait(timeout=5)
        transport.send("s", "fails")  # this thread falls over to Groq
        relabelled.set()
        thread.join(timeout=5)

        assert transport.label == "groq/y"
        assert seen["gemini thread"] == "gemini/x"


def test_only_gemini_and_groq_are_accepted_providers() -> None:
    base = {"database_url": "postgresql://x@db/x", "redis_url": "redis://r", "jwt_secret": "x"}
    assert Settings.model_validate({**base, "llm_provider": "groq"}).llm_provider == "groq"
    for retired in ("anthropic", "openai"):
        with pytest.raises(ValidationError):
            Settings.model_validate({**base, "llm_provider": retired})


def test_the_module_has_no_other_provider() -> None:
    assert not hasattr(llm_client, "AnthropicTransport")
