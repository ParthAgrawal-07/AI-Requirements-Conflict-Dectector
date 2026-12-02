"""The Gemini and Groq transports and the client factory (Keval — ADR-31, US-05, NFR-07).

White-box: the provider SDKs are replaced by small fakes in ``sys.modules`` so every error mapping
runs. The rule under test (ADR-31 §2) is that only *unavailability* (rate limit, 5xx, timeout,
network) becomes :class:`LLMUnavailableError` — the one error the fallback acts on — while bad
credentials, bad requests and refusals never fail over.
"""

import sys
import types
from collections.abc import Callable, Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr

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
    get_llm_client,
)
from app.core.config import get_settings

pytestmark = pytest.mark.unit


# ── Fake google-genai ───────────────────────────────────────────────────────────────────────


class GenaiClientError(Exception):
    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


class GenaiServerError(Exception):
    pass


class FakeGeminiModels:
    def __init__(self) -> None:
        self.outcome: Callable[[], Any] = lambda: SimpleNamespace(candidates=[], text="{}")
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.outcome()


@pytest.fixture
def genai(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    state = SimpleNamespace(models=FakeGeminiModels(), keys=[])

    genai_module = types.ModuleType("google.genai")

    def client(*, api_key: str, http_options: dict[str, object]) -> SimpleNamespace:
        state.keys.append(api_key)
        return SimpleNamespace(models=state.models)

    genai_module.Client = client  # type: ignore[attr-defined]
    types_module = types.ModuleType("google.genai.types")
    types_module.GenerateContentConfig = lambda **kw: kw  # type: ignore[attr-defined]
    types_module.HttpOptions = lambda **kw: kw  # type: ignore[attr-defined]
    types_module.HttpRetryOptions = lambda **kw: kw  # type: ignore[attr-defined]
    types_module.ThinkingConfig = lambda **kw: kw  # type: ignore[attr-defined]
    errors_module = types.ModuleType("google.genai.errors")
    errors_module.ClientError = GenaiClientError  # type: ignore[attr-defined]
    errors_module.ServerError = GenaiServerError  # type: ignore[attr-defined]
    genai_module.types = types_module  # type: ignore[attr-defined]
    genai_module.errors = errors_module  # type: ignore[attr-defined]
    google_module = types.ModuleType("google")
    google_module.genai = genai_module  # type: ignore[attr-defined]
    for name, module in {
        "google": google_module,
        "google.genai": genai_module,
        "google.genai.types": types_module,
        "google.genai.errors": errors_module,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    return state


def _raise(exc: BaseException) -> Callable[[], Any]:
    def fn() -> Any:
        raise exc

    return fn


class TestGeminiTransport:
    def test_sends_the_system_and_user_prompt_and_returns_the_text(
        self, genai: SimpleNamespace
    ) -> None:
        genai.models.outcome = lambda: SimpleNamespace(
            candidates=[SimpleNamespace(finish_reason="STOP")], text='{"ok": true}'
        )
        transport = GeminiTransport(api_key="k", model="gemini-x")
        assert transport.send("sys", "usr") == '{"ok": true}'
        assert transport.label == "gemini/gemini-x"
        assert genai.keys == ["k"]
        (call,) = genai.models.calls
        assert call["model"] == "gemini-x" and call["contents"] == "usr"
        assert call["config"] == {
            "system_instruction": "sys",
            "max_output_tokens": MAX_OUTPUT_TOKENS + DEFAULT_THINKING_HEADROOM,
            "thinking_config": None,
            "response_mime_type": None,
        }

    @pytest.mark.parametrize(
        ("error", "expected"),
        [
            (GenaiClientError("Too Many Requests", code=429), LLMUnavailableError),
            (GenaiClientError("RESOURCE_EXHAUSTED quota"), LLMUnavailableError),
            (GenaiClientError("400 invalid argument"), LLMError),
            (GenaiServerError("503"), LLMUnavailableError),
            (ConnectionError("reset"), LLMUnavailableError),
        ],
        ids=["429", "quota", "bad-request", "server", "network"],
    )
    def test_errors_map_to_unavailable_only_when_the_provider_is_down(
        self, genai: SimpleNamespace, error: Exception, expected: type[Exception]
    ) -> None:
        genai.models.outcome = _raise(error)
        with pytest.raises(LLMError) as raised:
            GeminiTransport(api_key="k").send("s", "u")
        assert type(raised.value) is expected

    @pytest.mark.parametrize("reason", ["SAFETY", "recitation", "BLOCKLIST", "PROHIBITED_CONTENT"])
    def test_a_safety_stop_is_a_refusal(self, genai: SimpleNamespace, reason: str) -> None:
        genai.models.outcome = lambda: SimpleNamespace(
            candidates=[SimpleNamespace(finish_reason=reason)], text="partial"
        )
        with pytest.raises(LLMRefusedError):
            GeminiTransport(api_key="k").send("s", "u")

    def test_a_candidate_without_a_finish_reason_is_fine(self, genai: SimpleNamespace) -> None:
        genai.models.outcome = lambda: SimpleNamespace(candidates=[SimpleNamespace()], text="ok")
        assert GeminiTransport(api_key="k").send("s", "u") == "ok"

    def test_an_empty_reply_is_an_output_error(self, genai: SimpleNamespace) -> None:
        genai.models.outcome = lambda: SimpleNamespace(text=None)
        with pytest.raises(LLMOutputError, match="returned no text"):
            GeminiTransport(api_key="k").send("s", "u")


# ── Fake groq ───────────────────────────────────────────────────────────────────────────────


@pytest.fixture
def groq(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    module = types.ModuleType("groq")
    names = [
        "AuthenticationError",
        "PermissionDeniedError",
        "NotFoundError",
        "BadRequestError",
        "RateLimitError",
        "APIStatusError",
        "APIConnectionError",
        "APITimeoutError",
    ]
    for name in names:
        setattr(module, name, type(name, (Exception,), {"message": f"{name} message"}))
    state = SimpleNamespace(module=module, outcome=None, calls=[], clients=[])

    def create(**kwargs: Any) -> Any:
        state.calls.append(kwargs)
        return state.outcome()

    def client(**kwargs: Any) -> SimpleNamespace:
        state.clients.append(kwargs)
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    module.Groq = client  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "groq", module)
    return state


def _groq_reply(content: str | None, finish_reason: str = "stop") -> Callable[[], Any]:
    return lambda: SimpleNamespace(
        choices=[
            SimpleNamespace(finish_reason=finish_reason, message=SimpleNamespace(content=content))
        ]
    )


class TestGroqTransport:
    def test_sends_both_messages_and_returns_the_content(self, groq: SimpleNamespace) -> None:
        groq.outcome = _groq_reply("hello")
        transport = GroqTransport(api_key="g", model="m", timeout_seconds=5, max_retries=1)
        assert transport.send("sys", "usr") == "hello"
        assert transport.label == "groq/m"
        assert groq.clients == [{"api_key": "g", "timeout": 5, "max_retries": 1}]
        assert groq.calls[0]["messages"] == [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "usr"},
        ]

    def test_no_content_is_an_output_error(self, groq: SimpleNamespace) -> None:
        groq.outcome = _groq_reply(None)
        with pytest.raises(LLMOutputError, match="returned no text"):
            GroqTransport(api_key="g").send("s", "u")

    def test_a_refusal_is_not_failed_over(self, groq: SimpleNamespace) -> None:
        groq.outcome = _groq_reply("no", finish_reason="refusal")
        with pytest.raises(LLMRefusedError):
            GroqTransport(api_key="g").send("s", "u")

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("AuthenticationError", LLMError),
            ("PermissionDeniedError", LLMError),
            ("NotFoundError", LLMError),
            ("BadRequestError", LLMError),
            ("RateLimitError", LLMUnavailableError),
            ("APIStatusError", LLMUnavailableError),
            ("APIConnectionError", LLMUnavailableError),
            ("APITimeoutError", LLMUnavailableError),
        ],
    )
    def test_errors_map_to_unavailable_only_when_the_provider_is_down(
        self, groq: SimpleNamespace, name: str, expected: type[Exception]
    ) -> None:
        groq.outcome = _raise(getattr(groq.module, name)())
        with pytest.raises(LLMError) as raised:
            GroqTransport(api_key="g").send("s", "u")
        assert type(raised.value) is expected


# ── Fallback, fake transport, factory ───────────────────────────────────────────────────────


def test_without_a_backup_unavailability_is_raised() -> None:
    with pytest.raises(LLMUnavailableError):
        FallbackTransport(FakeTransport(replies=[])).send("s", "u")


def test_the_fake_transport_runs_out_of_replies() -> None:
    fake = FakeTransport(replies=["one"])
    assert fake.send("s", "u") == "one"
    with pytest.raises(LLMUnavailableError):
        fake.send("s", "u")


@pytest.fixture
def factory(
    monkeypatch: pytest.MonkeyPatch, genai: SimpleNamespace, groq: SimpleNamespace
) -> Iterator[Any]:
    settings = get_settings()
    for name, value in {
        "gemini_api_key": None,
        "groq_api_key": None,
        "llm_api_key": None,
        "llm_provider": "gemini",
        "llm_fallback_provider": "groq",
    }.items():
        monkeypatch.setattr(settings, name, value)
    get_llm_client.cache_clear()

    def build(**overrides: Any) -> LLMClient | None:
        for name, value in overrides.items():
            if name.endswith("_key") and isinstance(value, str):
                value = SecretStr(value)
            monkeypatch.setattr(settings, name, value)
        get_llm_client.cache_clear()
        return get_llm_client()

    yield build
    get_llm_client.cache_clear()


def _transport(client: LLMClient | None) -> Any:
    assert client is not None
    return client._transport


class TestFactory:
    def test_gemini_with_groq_as_backup(self, factory: Any) -> None:
        transport = _transport(factory(gemini_api_key="gk", groq_api_key="qk"))
        assert isinstance(transport, FallbackTransport)
        assert isinstance(transport.primary, GeminiTransport)
        assert isinstance(transport.backup, GroqTransport)

    def test_gemini_alone_when_no_groq_key(self, factory: Any) -> None:
        assert isinstance(_transport(factory(gemini_api_key="gk")), GeminiTransport)

    def test_gemini_without_backup_when_the_fallback_is_off(self, factory: Any) -> None:
        transport = _transport(
            factory(gemini_api_key="gk", groq_api_key="qk", llm_fallback_provider="none")
        )
        assert isinstance(transport, GeminiTransport)

    def test_the_generic_key_is_used_for_gemini(self, factory: Any, genai: SimpleNamespace) -> None:
        assert isinstance(_transport(factory(llm_api_key="generic")), GeminiTransport)
        assert genai.keys == ["generic"]

    def test_groq_alone_when_gemini_has_no_key(self, factory: Any) -> None:
        assert isinstance(_transport(factory(groq_api_key="qk")), GroqTransport)

    def test_groq_as_the_chosen_provider(self, factory: Any, groq: SimpleNamespace) -> None:
        assert isinstance(_transport(factory(llm_provider="groq", llm_api_key="qk")), GroqTransport)
        assert groq.clients[-1]["api_key"] == "qk"

    @pytest.mark.parametrize("provider", ["gemini", "groq"])
    def test_no_key_means_rules_only_mode(self, factory: Any, provider: str) -> None:
        assert factory(llm_provider=provider) is None
