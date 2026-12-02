"""User services (Role 5): authentication, creation, lookup.

Workspace membership and roles live in ``app.services.membership`` / ``workspaces`` (Sprint 0).
"""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.core.security import (
    MAX_PASSWORD_LENGTH,
    dummy_password_hash,
    hash_password,
    password_needs_rehash,
    validate_password_strength,
    verify_password,
)
from app.models import PlatformRole, User

logger = logging.getLogger(__name__)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == normalize_email(email)))


def create_user(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str,
    platform_role: PlatformRole | None = None,
    commit: bool = True,
) -> User:
    """Create a user. Raises ``WeakPasswordError`` or ``ConflictError`` on invalid input.

    The user belongs to no workspace until a membership is added (``services.membership``).
    ``commit=False`` only flushes, so sign-up can stay atomic with redeeming the join code.
    """
    validate_password_strength(password)
    email = normalize_email(email)
    if get_user_by_email(db, email) is not None:
        raise ConflictError(f"A user with email {email} already exists")
    user = User(
        email=email,
        full_name=full_name.strip(),
        hashed_password=hash_password(password),
        platform_role=platform_role,
    )
    db.add(user)
    if commit:
        db.commit()
    else:
        db.flush()
    return user


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    """Return the user if credentials are valid and the account is active, else ``None``.

    Always performs exactly one Argon2 verification, whether or not the account exists, so
    timing doesn't reveal which emails are registered. The failure reason is logged
    server-side only — callers must return one generic error to the client.
    """
    if len(password) > MAX_PASSWORD_LENGTH:
        # No account can have such a password (the policy caps it), and hashing megabytes of
        # input on every guess is free work for an attacker. Says nothing about the e-mail.
        return None
    user = get_user_by_email(db, email)
    if user is None:
        verify_password(password, dummy_password_hash())
        logger.info("Login failed: unknown email")
        return None
    if not verify_password(password, user.hashed_password):
        logger.info("Login failed: wrong password for user %s", user.id)
        return None
    if not user.is_active:
        logger.warning("Login refused: user %s is deactivated", user.id)
        return None

    if password_needs_rehash(user.hashed_password):  # hashing parameters were raised since signup
        user.hashed_password = hash_password(password)
    user.last_login_at = datetime.now(UTC)
    db.commit()
    return user
