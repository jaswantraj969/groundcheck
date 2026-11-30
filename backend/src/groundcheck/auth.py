"""Passwords (Argon2id), session tokens and the two roles (admin, member).

A session token is 32 random bytes (URL-safe); only its SHA-256 is stored. Tokens expire after
`session_hours` and are revoked on logout. Login and token lookup go through SECURITY DEFINER
functions (migration 0002), because no tenant is known yet.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, cast

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from groundcheck.db.models import SessionToken, User

Role = Literal["admin", "member"]
ROLES: tuple[Role, ...] = ("admin", "member")
MIN_PASSWORD_LENGTH = 12
_hasher = PasswordHasher()
# Verified against when the e-mail is unknown, so a login takes about the same time either way.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    role: Role
    email: str


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"password must have at least {MIN_PASSWORD_LENGTH} characters")
    return _hasher.hash(password)


def verify_password(stored: str, password: str) -> bool:
    try:
        return _hasher.verify(stored, password)
    except (VerificationError, InvalidHashError):
        return False


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def authenticate(session: Session, email: str, password: str) -> Principal | None:
    """Check an e-mail and password (anonymous scope). None when either is wrong."""
    email = email.strip().lower()
    row = session.execute(text("SELECT * FROM gc_login_lookup(:e)"), {"e": email}).first()
    if row is None:
        verify_password(_DUMMY_HASH, password)
        return None
    if not verify_password(row.password_hash, password) or row.disabled:
        return None
    return Principal(row.user_id, row.tenant_id, cast(Role, row.role), email)


def start_session(session: Session, principal: Principal, hours: int) -> str:
    """Create a session token (tenant scope of the principal). Returns the token itself."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    session.add(
        SessionToken(
            token_hash=token_hash(token),
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            created_at=now,
            expires_at=now + timedelta(hours=hours),
        )
    )
    return token


def resolve(session: Session, token: str) -> Principal | None:
    """The principal for a live token (anonymous scope), or None."""
    row = session.execute(
        text("SELECT * FROM gc_session_lookup(:h)"), {"h": token_hash(token)}
    ).first()
    if row is None:
        return None
    return Principal(row.user_id, row.tenant_id, cast(Role, row.role), row.email)


def end_session(session: Session, token: str) -> None:
    session.execute(delete(SessionToken).where(SessionToken.token_hash == token_hash(token)))


def new_user(tenant_id: uuid.UUID, email: str, password: str, role: str) -> User:
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    email = email.strip().lower()
    if "@" not in email or len(email) > 320:
        raise ValueError("invalid e-mail address")
    return User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        email=email,
        password_hash=hash_password(password),
        role=role,
        disabled=False,
        created_at=datetime.now(UTC),
    )
