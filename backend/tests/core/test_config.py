"""Unit tests for settings validation — no database needed."""

import pytest
from pydantic import ValidationError

from app.core.config import Environment, Settings

GOOD_SECRET = "a-genuinely-random-secret-with-plenty-of-length-0123456789"
BASE = {
    "database_url": "postgresql://u:p@db:5432/app",
    "redis_url": "redis://redis:6379/0",
    "jwt_secret": GOOD_SECRET,
    "join_code_pepper": "another-genuinely-random-pepper-0123456789abcdef",
}


def make(**overrides: object) -> Settings:
    return Settings(_env_file=None, **{**BASE, **overrides})  # type: ignore[arg-type]


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENVIRONMENT", raising=False)  # the test session itself runs as "test"
    settings = make()
    assert settings.environment is Environment.DEVELOPMENT
    assert settings.access_token_expire_minutes == 60
    assert settings.max_upload_size_bytes == 25 * 1024 * 1024
    assert settings.similarity_threshold_default == 0.60
    assert settings.cors_allowed_origins == ["http://localhost:5173"]
    assert not settings.use_json_logs


@pytest.mark.parametrize(
    ("given", "expected_prefix"),
    [
        ("postgres://u:p@h/db", "postgresql+psycopg2://u:p@h/db"),
        ("postgresql://u:p@h/db", "postgresql+psycopg2://u:p@h/db"),
        ("postgresql+psycopg2://u:p@h/db", "postgresql+psycopg2://u:p@h/db"),
    ],
)
def test_database_url_is_normalised(given: str, expected_prefix: str) -> None:
    assert make(database_url=given).database_url == expected_prefix


def test_non_postgres_database_url_rejected() -> None:
    with pytest.raises(ValidationError):
        make(database_url="mysql://u:p@h/db")


def test_cors_origins_parsed_from_comma_separated_string() -> None:
    settings = make(cors_allowed_origins="http://a.test, https://b.test ,,")
    assert settings.cors_allowed_origins == ["http://a.test", "https://b.test"]


def test_cors_origins_given_as_a_list_are_kept_as_they_are() -> None:
    settings = make(cors_allowed_origins=["http://a.test", "https://b.test"])
    assert settings.cors_allowed_origins == ["http://a.test", "https://b.test"]


def test_cors_origins_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "http://a.test,http://b.test")
    assert Settings(_env_file=None).cors_allowed_origins == ["http://a.test", "http://b.test"]  # type: ignore[call-arg]


@pytest.mark.parametrize("name", ["SIMILARITY_THRESHOLD", "SIMILARITY_THRESHOLD_DEFAULT"])
def test_similarity_threshold_accepts_both_env_names(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    # Clear both names so values from .env / docker-compose don't leak in
    monkeypatch.delenv("SIMILARITY_THRESHOLD", raising=False)
    monkeypatch.delenv("SIMILARITY_THRESHOLD_DEFAULT", raising=False)
    monkeypatch.setenv(name, "0.6")
    assert Settings(_env_file=None).similarity_threshold_default == 0.6  # type: ignore[call-arg]


def test_similarity_threshold_must_be_a_probability() -> None:
    with pytest.raises(ValidationError):
        make(similarity_threshold_default=1.5)


@pytest.mark.parametrize("environment", ["staging", "production"])
class TestProductionSafety:
    def test_short_secret_rejected(self, environment: str) -> None:
        with pytest.raises(ValidationError, match="JWT_SECRET"):
            make(environment=environment, jwt_secret="too-short")

    def test_dev_placeholder_secret_rejected(self, environment: str) -> None:
        with pytest.raises(ValidationError, match="JWT_SECRET"):
            make(environment=environment, jwt_secret="dev-only-" + "x" * 60)

    @pytest.mark.parametrize("pepper", ["short", "dev-only-" + "x" * 60])
    def test_weak_join_code_pepper_rejected(self, environment: str, pepper: str) -> None:
        with pytest.raises(ValidationError, match="JOIN_CODE_PEPPER"):
            make(environment=environment, join_code_pepper=pepper)

    def test_wildcard_cors_rejected(self, environment: str) -> None:
        with pytest.raises(ValidationError, match="CORS"):
            make(environment=environment, cors_allowed_origins="*")

    def test_strong_config_accepted_and_uses_json_logs(self, environment: str) -> None:
        settings = make(environment=environment)
        assert settings.use_json_logs


def test_weak_secret_is_fine_in_development_and_test() -> None:
    make(environment="development", jwt_secret="dev-only-short")
    make(environment="test", jwt_secret="whatever")


def test_secret_is_not_leaked_by_repr() -> None:
    assert GOOD_SECRET not in repr(make())


class TestRefreshCookie:
    @pytest.mark.parametrize(
        ("environment", "secure"),
        [("development", False), ("test", False), ("staging", True), ("production", True)],
    )
    def test_secure_by_default_outside_development(self, environment: str, secure: bool) -> None:
        assert make(environment=environment).refresh_cookie_is_secure is secure

    def test_an_explicit_setting_wins(self) -> None:
        assert make(environment="development", refresh_cookie_secure=True).refresh_cookie_is_secure

    def test_samesite_none_needs_a_secure_cookie(self) -> None:
        with pytest.raises(ValidationError, match="REFRESH_COOKIE_SAMESITE"):
            make(environment="development", refresh_cookie_samesite="none")
        make(environment="production", refresh_cookie_samesite="none")  # secure by default: fine


@pytest.mark.parametrize("provider", ["anthropic", "openai", "unknown"])
def test_unsupported_provider_is_rejected_at_startup(provider: str) -> None:
    with pytest.raises(ValidationError):
        make(llm_provider=provider)


class TestOpenSignupNeedsMail:
    """ADR-37: open sign-up in staging/production must be able to send its verification e-mail."""

    PRODUCTION = {"environment": "production", "open_signup_enabled": True}

    def test_production_open_signup_without_smtp_is_refused(self) -> None:
        with pytest.raises(ValidationError, match="SMTP_HOST"):
            make(**self.PRODUCTION, app_base_url="https://rcd.example")

    def test_production_open_signup_needs_an_https_app_url(self) -> None:
        with pytest.raises(ValidationError, match="APP_BASE_URL"):
            make(**self.PRODUCTION, smtp_host="smtp.example", app_base_url="http://rcd.example")

    def test_production_open_signup_with_smtp_and_https_starts(self) -> None:
        settings = make(
            **self.PRODUCTION, smtp_host="smtp.example", app_base_url="https://rcd.example"
        )
        assert settings.open_signup_enabled

    def test_production_without_open_signup_needs_no_smtp(self) -> None:
        assert make(environment="production").smtp_host is None
