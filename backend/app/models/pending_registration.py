"""PendingRegistration model (Parth — ADR-37).

Open sign-up does not create an account until the e-mail address is verified. Until then the
request waits here: the password already hashed (Argon2, as on ``users``), and only a SHA-256 of
the single-use link token — the token itself exists only in the e-mail.

Several rows may exist for one address: whoever registers with someone else's address cannot
verify it, and must not stop the owner from registering. Verifying one row removes the rest.
"""

from datetime import datetime

from sqlalchemy import DateTime, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin


class PendingRegistration(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "pending_registrations"
    __table_args__ = (Index("ix_pending_registrations_email", "email"),)

    email: Mapped[str] = mapped_column(String(320))  # normalised, like users.email
    full_name: Mapped[str] = mapped_column(String(200))
    hashed_password: Mapped[str] = mapped_column(String(255))
    workspace_name: Mapped[str] = mapped_column(String(120))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 hex
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
