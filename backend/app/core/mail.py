"""Outgoing e-mail (Parth — ADR-37).

The only mail the product sends is for open sign-up: the verification link, or a note to an
address that already has an account. Everything goes through :class:`Mailer`, chosen by
:func:`get_mailer`:

* :class:`SmtpMailer` when ``SMTP_HOST`` is set — any SMTP relay, using only the standard library;
* :class:`LogMailer` in development/test without SMTP — the message is written to the log so the
  flow can be tried locally. Staging/production refuse to start with open sign-up and no SMTP
  (``Settings._enforce_production_safety``), so a link is never logged there.

Routes send after the response (FastAPI background tasks): SMTP latency then neither slows the
request nor tells a caller which branch was taken. A failure is logged, never raised to anyone —
the person can ask for a new link by registering again.
"""

import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Environment, Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    body: str  # plain text


class Mailer(Protocol):
    def send(self, mail: Mail) -> None: ...


class SmtpMailer:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def send(self, mail: Mail) -> None:
        s = self._settings
        if s.smtp_host is None:  # get_mailer only builds this when it is set
            raise RuntimeError("SMTP_HOST is not configured")
        message = EmailMessage()
        message["From"] = s.mail_from
        message["To"] = mail.to
        message["Subject"] = mail.subject
        message.set_content(mail.body)

        context = ssl.create_default_context()
        try:
            if s.smtp_security == "ssl":
                with smtplib.SMTP_SSL(
                    s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds, context=context
                ) as smtp:
                    self._login_and_send(smtp, message)
            else:
                with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds) as smtp:
                    if s.smtp_security == "starttls":
                        smtp.starttls(context=context)
                    self._login_and_send(smtp, message)
        except (smtplib.SMTPException, OSError) as exc:
            # Never the recipient or the body: the body carries a sign-up token.
            logger.error("Sending e-mail failed (%s)", type(exc).__name__)

    def _login_and_send(self, smtp: smtplib.SMTP, message: EmailMessage) -> None:
        s = self._settings
        if s.smtp_username and s.smtp_password:
            smtp.login(s.smtp_username, s.smtp_password.get_secret_value())
        smtp.send_message(message)


class LogMailer:
    """Development only: writes the message to the log instead of sending it."""

    def send(self, mail: Mail) -> None:
        logger.warning(
            "No SMTP_HOST configured — e-mail not sent. To: %s\nSubject: %s\n\n%s",
            mail.to,
            mail.subject,
            mail.body,
        )


def get_mailer() -> Mailer:
    """FastAPI dependency. Tests override it with an in-memory mailer."""
    settings = get_settings()
    if settings.smtp_host:
        return SmtpMailer(settings)
    if settings.environment in (Environment.DEVELOPMENT, Environment.TEST):
        return LogMailer()
    raise RuntimeError("SMTP_HOST is not configured")  # unreachable: refused at startup
