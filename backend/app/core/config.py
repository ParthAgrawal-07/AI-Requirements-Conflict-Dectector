"""Application settings (Role 5 — Backend API & Orchestration).

Single source of truth for configuration. Every value comes from environment variables
(12-factor); a local ``.env`` file is read as a convenience. Invalid or missing required
values fail fast at startup instead of surfacing as confusing errors later.

Usage::

    from app.core.config import get_settings

    settings = get_settings()
"""

from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

MIN_PRODUCTION_SECRET_LENGTH = 32
DEV_SECRET_PREFIX = "dev-only"  # noqa: S105 — a placeholder marker, not a credential


Effort = Literal["low", "medium", "high", "xhigh", "max"]  # LLM effort levels (Keval)


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Typed, validated application configuration."""

    model_config = SettingsConfigDict(
        # Works from backend/ (local dev) and from the repo root; real env vars always win.
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",  # .env also carries POSTGRES_*, VITE_* etc. for other services
        case_sensitive=False,
        populate_by_name=True,
    )

    # ── Runtime ───────────────────────────────────────────
    environment: Environment = Environment.DEVELOPMENT
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # ── Infrastructure ────────────────────────────────────
    database_url: str
    redis_url: str

    # ── Auth (FR-37, NFR-11, NFR-12) ──────────────────────
    jwt_secret: SecretStr
    access_token_expire_minutes: int = Field(default=60, ge=1, le=24 * 60)
    # US-19 silent re-login: the refresh token lives in an HttpOnly cookie and is rotated on every
    # use, so this is how long a tab may stay idle before its user has to sign in again.
    refresh_token_expire_days: int = Field(default=14, ge=1, le=90)
    # "none" is needed when the SPA and the API are on different sites (e.g. Vercel + Render);
    # it requires a Secure cookie. "lax" works when both share a site (localhost, one domain).
    refresh_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    # None = Secure everywhere except development/test (plain-http localhost).
    refresh_cookie_secure: bool | None = None
    # FR-43: who may create workspaces. False = platform admins only (the CLI creates the first
    # one); True = any signed-in user.
    allow_user_workspace_creation: bool = False
    # ADR-37 (amends SX-02): True lets anyone create an account together with a new workspace they
    # own (POST /auth/register), for a public deployment serving many organisations. The account
    # exists only once its e-mail address is verified through a link we send. False keeps sign-up
    # invite-only: an account then needs a join code. Join codes work either way.
    open_signup_enabled: bool = False
    # ADR-37: how long an e-mail verification link stays valid.
    email_verification_ttl_hours: int = Field(default=24, ge=1, le=168)
    # The public address of the web app, used to build links in e-mails (no trailing slash).
    app_base_url: str = "http://localhost:5173"

    # ── Outgoing e-mail (ADR-37) ──────────────────────────
    # Any SMTP relay works (Gmail app password, Brevo, SendGrid, Resend, Mailgun...). Unset
    # SMTP_HOST in development/test prints messages to the log instead; staging/production with
    # open sign-up refuse to start without it.
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    # starttls: port 587; ssl: implicit TLS, port 465; none: only for a local relay or Mailpit.
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    mail_from: str = "CohereSpace <no-reply@localhost>"
    smtp_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    # NFR-35: sign-up attempts (with a code or open) are limited per IP and per e-mail address.
    signup_attempts_per_minute: int = Field(default=5, ge=1, le=1000)
    # NFR-35: password guesses. Per e-mail stops a distributed guess at one account; per address
    # is looser because a campus or office shares one NAT address.
    login_attempts_per_minute: int = Field(default=10, ge=1, le=1000)
    login_ip_attempts_per_minute: int = Field(default=30, ge=1, le=1000)
    # How many reverse proxies sit in front of the API (Render, nginx...). Needed so rate limits
    # key on the real client address: with 0 the socket peer is used and X-Forwarded-For is
    # ignored (it can be forged); with N, the N-th entry from the right is trusted.
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)
    # US-25, NFR-35: the key of the join-code HMAC. Never stored in the database, so a leaked dump
    # cannot be brute-forced offline (a code has only 40 bits). Rotating it invalidates every code.
    join_code_pepper: SecretStr = SecretStr("dev-only-join-code-pepper-change-me-0123456789")
    # NFR-35: `POST /join` attempts per client address and per user, per fixed window.
    join_attempts_per_window: int = Field(default=10, ge=1, le=1000)
    join_attempt_window_seconds: int = Field(default=600, ge=1, le=24 * 60 * 60)

    # ── Real time (US-03, US-29) ──────────────────────────
    # "redis": events fan out between API processes over Redis pub/sub (every deployment).
    # "memory": in-process only — tests and a single `uvicorn` without Redis.
    realtime_bus: Literal["redis", "memory"] = "redis"
    # US-29: chat messages (posts, replies, edits) per user per minute.
    messages_per_minute: int = Field(default=30, ge=1, le=1000)

    # ── HTTP ──────────────────────────────────────────────
    cors_allowed_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    # ── Uploads (FR-02, used from Sprint 1) ───────────────
    max_upload_size_mb: int = Field(default=25, ge=1, le=500)
    upload_dir: Path = Path("./uploads")

    # ── Pipeline defaults (FR-10, owned by Roles 2/3) ─────
    # The threshold a new project starts with (US-06 lets its manager tune it). 0.75 passed only
    # half the labelled issue pairs (ADR-33); 0.60 passes 85% (document) and 76% (posts) for about
    # twice the pairs of 0.70, which one-vs-many calls (``llm_pair_group_size``) make affordable.
    similarity_threshold_default: float = Field(
        default=0.60,
        ge=0.0,
        le=1.0,
        # .env.example historically used SIMILARITY_THRESHOLD; docs use *_DEFAULT. Accept both.
        validation_alias=AliasChoices("SIMILARITY_THRESHOLD_DEFAULT", "SIMILARITY_THRESHOLD"),
    )
    # Heet (US-05): neighbours per requirement sent to the classifier. Recall over cost: raise it
    # before lowering the similarity threshold.
    candidate_top_k: int = Field(default=10, ge=1, le=50)
    # ADR-35 hybrid candidates (ADR-30 S1–S4): similarity alone passed 79% of the labelled issue
    # pairs at 0.60. A pair is also a candidate when it is among a requirement's
    # ``candidate_nearest_floor`` nearest neighbours whatever their similarity, among its
    # ``candidate_lexical_top`` neighbours by shared rare terms (at least
    # ``candidate_lexical_min_shared`` of them), or when the two state opposed concepts about a
    # shared term. Measured on benchmark v2: 56 of 57 labelled pairs. 0 / false switches one off.
    candidate_nearest_floor: int = Field(default=4, ge=0, le=50)
    candidate_lexical_top: int = Field(default=3, ge=0, le=50)
    candidate_lexical_min_shared: int = Field(default=2, ge=1, le=10)
    candidate_opposed_concepts: bool = True
    # Hand-off (``app.embeddings.handoff``): a pair is also a candidate when one requirement uses
    # what the other establishes — a stored or configured value, a state, a capability, an
    # artifact. Reaches dependencies worded differently; on benchmark v2 it fires on 30 pairs,
    # 11 of them labelled dependencies (eval/reports/handoff.md).
    candidate_handoff: bool = True
    # ADR-38: a fine-tuned NLI cross-encoder orders the pending pairs of a run so the likeliest
    # conflicts and duplicates are classified first when the LLM budget runs out mid-run. A
    # Hugging Face model id or a local folder; empty switches it off (pairs keep the old order).
    # It only orders — it never drops a pair or decides a category (ADR-30 §2, DR-10).
    nli_model: str = ""
    nli_batch_size: int = Field(default=16, ge=1, le=256)
    # Heet (US-51, FR-83): the composer's "similar requirements" panel. Lower than the candidate
    # threshold on purpose — a hint is cheap to ignore, a missed duplicate is not.
    similar_hint_min_similarity: float = Field(default=0.5, ge=0, le=1)
    similar_requests_per_minute: int = Field(default=60, ge=1, le=1000)
    # US-51: limit authoring requests per member in addition to the project budget.
    preflight_requests_per_minute: int = Field(default=6, ge=1, le=1000)
    wording_requests_per_minute: int = Field(default=6, ge=1, le=1000)
    llm_provider: Literal["gemini", "groq"] = "gemini"  # ADR-31: no other provider
    llm_fallback_provider: Literal["groq", "none"] | None = "groq"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"  # llama-3.3-70b-versatile was retired from Groq
    llm_api_key: SecretStr | None = None
    llm_model: str = "gemini-2.5-flash"
    llm_effort: Effort = "low"
    llm_timeout_seconds: float = Field(default=60.0, gt=0, le=600)
    llm_max_retries: int = Field(default=2, ge=0, le=6)  # transport retries (429, 5xx, network)
    # US-05: re-asks when a reply does not validate against the schema; then the pair is failed.
    llm_output_retries: int = Field(default=3, ge=0, le=5)
    # NFR-28: candidate pairs that share a requirement are classified in one call, at most this
    # many per call (the posted requirement against its neighbours: one call at top-k 10).
    # 1 sends one call per pair, as before ADR-34.
    llm_pair_group_size: int = Field(default=10, ge=1, le=20)
    # Keval: a pair the classifier called None on which the hand-off fires gets one more, directed
    # call (prompt ``handoff_v1``): does A use what B establishes? On benchmark v2 every labelled
    # dependency the classifier missed was such a pair (eval/reports/handoff.md).
    llm_handoff_verifier: bool = True
    # Keval (NFR-28, US-31): "redis" counts every call against the project's monthly budget;
    # "unlimited" switches the guard off (local experiments only).
    llm_budget_backend: Literal["redis", "unlimited"] = "redis"
    # Calls made outside any project (e.g. drafting a brief before a project exists) per month.
    llm_platform_monthly_calls: int = Field(default=200, ge=0, le=100_000)

    # ── Validators ────────────────────────────────────────
    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        # Heroku/Render/Railway historically hand out "postgres://"; SQLAlchemy 2 rejects it.
        if value.startswith("postgres://"):
            value = "postgresql://" + value.removeprefix("postgres://")
        # A bare "postgresql://" means psycopg2 on SQLAlchemy 2.0 but psycopg (v3) on 2.1+.
        # Pin the driver we ship (psycopg2-binary) so behaviour never depends on the version.
        if value.startswith("postgresql://"):
            value = "postgresql+psycopg2://" + value.removeprefix("postgresql://")
        if not value.startswith("postgresql"):
            raise ValueError("DATABASE_URL must be a PostgreSQL URL (postgresql://...)")
        return value

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> Self:
        if self.environment in (Environment.STAGING, Environment.PRODUCTION):
            secret = self.jwt_secret.get_secret_value()
            if len(secret) < MIN_PRODUCTION_SECRET_LENGTH or secret.startswith(DEV_SECRET_PREFIX):
                raise ValueError(
                    "JWT_SECRET is too weak for staging/production: use at least "
                    f"{MIN_PRODUCTION_SECRET_LENGTH} random characters — generate one with "
                    '`python -c "import secrets; print(secrets.token_urlsafe(48))"`'
                )
            pepper = self.join_code_pepper.get_secret_value()
            if len(pepper) < MIN_PRODUCTION_SECRET_LENGTH or pepper.startswith(DEV_SECRET_PREFIX):
                raise ValueError(
                    "JOIN_CODE_PEPPER is too weak for staging/production: use at least "
                    f"{MIN_PRODUCTION_SECRET_LENGTH} random characters"
                )
            if "*" in self.cors_allowed_origins:
                raise ValueError("CORS_ALLOWED_ORIGINS must list explicit origins, not '*'")
            if self.open_signup_enabled and not self.smtp_host:
                raise ValueError(
                    "OPEN_SIGNUP_ENABLED needs SMTP_HOST in staging/production: verification "
                    "e-mails would otherwise never be sent"
                )
            if self.open_signup_enabled and not self.app_base_url.startswith("https://"):
                raise ValueError("APP_BASE_URL must be the https:// address of the web app")
        if self.refresh_cookie_samesite == "none" and not self.refresh_cookie_is_secure:
            raise ValueError("REFRESH_COOKIE_SAMESITE=none requires a Secure cookie")
        return self

    # ── Derived helpers ───────────────────────────────────
    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION

    @property
    def refresh_cookie_is_secure(self) -> bool:
        if self.refresh_cookie_secure is not None:
            return self.refresh_cookie_secure
        return self.environment not in (Environment.DEVELOPMENT, Environment.TEST)

    @property
    def use_json_logs(self) -> bool:
        return self.environment in (Environment.STAGING, Environment.PRODUCTION)

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance (call ``get_settings.cache_clear()`` in tests)."""
    return Settings()  # type: ignore[call-arg]  # required fields come from the environment
