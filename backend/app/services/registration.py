"""Open sign-up with e-mail verification (Parth — ADR-37, FR-37, FR-43, NFR-35).

Two steps, so that no account exists for an address its owner has not confirmed:

1. :func:`start_registration` (``POST /auth/register``) checks the password policy, hashes the
   password and stores a :class:`PendingRegistration` with the SHA-256 of a random single-use
   token. It returns the e-mail to send: a link to ``/verify-email?token=…``. If the address
   already has an account it stores nothing and returns a "you already have an account" note
   instead. The caller always answers the same "check your inbox" — and both paths pay for one
   Argon2 hash — so the route does not tell anyone which addresses are registered.
2. :func:`verify_registration` (``POST /auth/register/verify``) trades the token for the account:
   the user, a new workspace and the user's Owner membership, in one transaction. The pending
   rows for that address are removed; an expired, used or unknown token gets one generic error.

Someone who registers with another person's address never receives the link, so the account is
never created, and the owner can still register: each attempt is its own pending row.
"""

import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BadRequestError, SignupRefusedError, VerificationInvalidError
from app.core.mail import Mail
from app.core.security import WeakPasswordError, hash_password, validate_password_strength
from app.models import Membership, PendingRegistration, User
from app.services.signup import SignupResult
from app.services.users import get_user_by_email, normalize_email
from app.services.workspaces import create_workspace

logger = logging.getLogger(__name__)

ALREADY_REGISTERED = (
    "An account with this e-mail address already exists. Sign in instead, or create an account "
    "with a different address."
)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def start_registration(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str,
    workspace_name: str,
) -> Mail:
    """Store a pending registration and return the e-mail to send (see the module docstring)."""
    email = normalize_email(email)
    try:
        validate_password_strength(password)  # first: it says nothing about the e-mail
    except WeakPasswordError as exc:
        raise BadRequestError(str(exc), code="weak_password") from None

    settings = get_settings()
    base_url = settings.app_base_url.rstrip("/")
    hashed_password = hash_password(password)  # on both paths, so timing tells nothing
    now = _now()
    db.execute(delete(PendingRegistration).where(PendingRegistration.expires_at < now))

    if get_user_by_email(db, email) is not None:
        db.commit()
        return Mail(
            to=email,
            subject="You already have an account",
            body=(
                "Someone (hopefully you) tried to create a new account with this e-mail address,\n"
                "but it already has one.\n\n"
                f"Sign in here: {base_url}/login\n\n"
                "If this was not you, you can ignore this message. Nothing has changed.\n"
            ),
        )

    token = secrets.token_urlsafe(32)
    ttl_hours = settings.email_verification_ttl_hours
    db.add(
        PendingRegistration(
            email=email,
            full_name=full_name.strip(),
            hashed_password=hashed_password,
            workspace_name=workspace_name.strip(),
            token_hash=_token_hash(token),
            expires_at=now + timedelta(hours=ttl_hours),
        )
    )
    db.commit()
    return Mail(
        to=email,
        subject="Confirm your e-mail address",
        body=(
            f"Hello {full_name.strip()},\n\n"
            "Confirm your e-mail address to finish creating your account and the workspace\n"
            f'"{workspace_name.strip()}":\n\n'
            f"{base_url}/verify-email?token={token}\n\n"
            f"The link works once and expires in {ttl_hours} hours.\n"
            "If you did not ask for an account, ignore this message: none will be created.\n"
        ),
    )


def verify_registration(db: Session, *, token: str) -> SignupResult:
    """Create the account, its workspace and Owner membership from a valid token, atomically."""
    pending = db.scalars(
        select(PendingRegistration)
        .where(PendingRegistration.token_hash == _token_hash(token))
        .with_for_update()
    ).one_or_none()
    if pending is None or pending.expires_at <= _now():
        db.rollback()
        raise VerificationInvalidError()

    email, workspace_name = pending.email, pending.workspace_name
    user = User(email=email, full_name=pending.full_name, hashed_password=pending.hashed_password)
    db.execute(delete(PendingRegistration).where(PendingRegistration.email == email))
    if get_user_by_email(db, email) is not None:  # registered some other way since
        db.commit()
        raise SignupRefusedError(ALREADY_REGISTERED)

    db.add(user)
    try:
        db.flush()
    except IntegrityError:  # lost a race for the same e-mail
        db.rollback()
        raise SignupRefusedError(ALREADY_REGISTERED) from None

    try:
        workspace = create_workspace(db, owner=user, name=workspace_name)  # commits
    except Exception:
        db.rollback()
        logger.exception("Creating the workspace failed while verifying a registration")
        raise
    membership = db.scalars(
        select(Membership).where(
            Membership.workspace_id == workspace.id, Membership.user_id == user.id
        )
    ).one()
    return SignupResult(user=user, status="joined", membership=membership)
