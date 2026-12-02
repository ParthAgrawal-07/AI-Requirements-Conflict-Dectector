"""Outgoing e-mail (ADR-37) — no SMTP server needed: smtplib is replaced by a fake."""

import logging
from typing import Any

import pytest

from app.core import mail as mail_module
from app.core.config import Environment, get_settings
from app.core.mail import LogMailer, Mail, SmtpMailer, get_mailer

MESSAGE = Mail(to="asha@acme.example", subject="Confirm", body="link: https://x/verify?token=t0k")


class FakeSMTP:
    instances: list["FakeSMTP"] = []

    def __init__(self, host: str, port: int, timeout: float, **kwargs: Any) -> None:
        self.host, self.port, self.timeout = host, port, timeout
        self.calls: list[str] = []
        self.sent: list[Any] = []
        FakeSMTP.instances.append(self)

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *exc: object) -> None:
        self.calls.append("quit")

    def starttls(self, context: Any = None) -> None:
        self.calls.append("starttls")

    def login(self, user: str, password: str) -> None:
        self.calls.append(f"login:{user}:{password}")

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


@pytest.fixture
def smtp(monkeypatch: pytest.MonkeyPatch) -> type[FakeSMTP]:
    FakeSMTP.instances = []
    monkeypatch.setattr(mail_module.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mail_module.smtplib, "SMTP_SSL", FakeSMTP)
    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_host", "smtp.example")
    monkeypatch.setattr(settings, "smtp_port", 587)
    monkeypatch.setattr(settings, "smtp_username", "mailer")
    monkeypatch.setattr(settings, "smtp_password", None)
    monkeypatch.setattr(settings, "mail_from", "RCD <no-reply@rcd.example>")
    return FakeSMTP


def test_smtp_uses_starttls_logs_in_and_sends(
    smtp: type[FakeSMTP], monkeypatch: pytest.MonkeyPatch
) -> None:
    from pydantic import SecretStr

    monkeypatch.setattr(get_settings(), "smtp_password", SecretStr("app-password"))

    SmtpMailer(get_settings()).send(MESSAGE)

    (client,) = smtp.instances
    assert (client.host, client.port) == ("smtp.example", 587)
    assert client.calls[:2] == ["starttls", "login:mailer:app-password"]
    (message,) = client.sent
    assert message["To"] == "asha@acme.example"
    assert message["From"] == "RCD <no-reply@rcd.example>"
    assert message["Subject"] == "Confirm"
    assert "token=t0k" in message.get_content()


def test_smtp_without_credentials_does_not_log_in(smtp: type[FakeSMTP]) -> None:
    SmtpMailer(get_settings()).send(MESSAGE)
    assert not any(call.startswith("login") for call in smtp.instances[0].calls)


def test_a_failed_send_is_logged_without_the_recipient_or_body(
    monkeypatch: pytest.MonkeyPatch, smtp: type[FakeSMTP], caplog: pytest.LogCaptureFixture
) -> None:
    def refuse(self: FakeSMTP, message: Any) -> None:
        raise mail_module.smtplib.SMTPRecipientsRefused({})

    monkeypatch.setattr(FakeSMTP, "send_message", refuse)
    with caplog.at_level(logging.ERROR):
        SmtpMailer(get_settings()).send(MESSAGE)  # does not raise

    assert "Sending e-mail failed" in caplog.text
    assert "asha@acme.example" not in caplog.text and "t0k" not in caplog.text


def test_get_mailer_uses_smtp_when_configured(smtp: type[FakeSMTP]) -> None:
    assert isinstance(get_mailer(), SmtpMailer)


def test_get_mailer_logs_in_development_without_smtp(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "smtp_host", None)
    monkeypatch.setattr(get_settings(), "environment", Environment.DEVELOPMENT)
    assert isinstance(get_mailer(), LogMailer)
