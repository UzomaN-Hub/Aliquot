"""Passwords, access tokens and refresh tokens (ARCHITECTURE.md §9, decision 013)."""

import asyncio
import hashlib
import os
import secrets
import weakref
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.core.errors import AppError

# ── Passwords: Argon2id ──────────────────────────────────────────────────
# Deliberately slow (about 50 to 100 ms) so a stolen hash is expensive to crack.
_hasher = PasswordHasher()

# Verified against when the email is unknown, so "no such user" takes as long as
# "wrong password" and response time can't reveal which emails exist.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


# ── Password checks under load (decision 067) ─────────────────────────────
# Argon2 is slow on purpose, so it must never run on the event loop (it would freeze
# every other request) and only a few may run at once. A storm of sign-ins then gets
# quick, clean 429s instead of queueing for half a minute and starving colleagues.
PASSWORD_SLOTS = max(os.cpu_count() or 2, 2)  # about one Argon2 check per CPU core
PASSWORD_SLOT_WAIT_SECONDS = 2.0
_slots: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = (
    weakref.WeakKeyDictionary()
)
_holding_slot: ContextVar[bool] = ContextVar("holding_password_slot", default=False)


def sign_in_busy() -> AppError:
    return AppError(
        429,
        "sign_in_busy",
        "Many people are signing in right now. Try again in a few seconds.",
    )


@asynccontextmanager
async def password_slot() -> AsyncIterator[None]:
    """One of the few places for a password check. Take it BEFORE opening a database
    transaction, so waiting requests hold no connection. Waits at most 2 s, then
    refuses with a 429. Re-entrant: inside it, the helpers below don't ask again."""
    if _holding_slot.get():
        yield
        return
    loop = asyncio.get_running_loop()
    slots = _slots.get(loop)
    if slots is None:  # one per event loop (tests run several)
        slots = _slots[loop] = asyncio.Semaphore(PASSWORD_SLOTS)
    try:
        await asyncio.wait_for(slots.acquire(), PASSWORD_SLOT_WAIT_SECONDS)
    except TimeoutError:
        raise sign_in_busy() from None
    token = _holding_slot.set(True)
    try:
        yield
    finally:
        _holding_slot.reset(token)
        slots.release()


async def check_password(password_hash: str | None, password: str) -> bool:
    """`verify_password`, on a worker thread, within a password slot."""
    async with password_slot():
        return await asyncio.to_thread(verify_password, password_hash, password)


async def make_password_hash(password: str) -> str:
    """`hash_password`, on a worker thread, within a password slot."""
    async with password_slot():
        return await asyncio.to_thread(hash_password, password)


def password_needs_rehash(password_hash: str) -> bool:
    """True when the hashing cost was raised since this hash was made."""
    return _hasher.check_needs_rehash(password_hash)


# ── Access tokens: short-lived JWT, kept in memory by the browser ────────
_ALGORITHM = "HS256"
_AUDIENCE = "lab"


@dataclass(frozen=True)
class AccessClaims:
    user_id: UUID
    lab_id: UUID
    session_id: UUID
    roles: tuple[str, ...]
    sections: tuple[str, ...]


def create_access_token(claims: AccessClaims, now: datetime | None = None) -> str:
    settings = get_settings()
    issued = now or datetime.now(UTC)
    payload = {
        "sub": str(claims.user_id),
        "lab": str(claims.lab_id),
        "sid": str(claims.session_id),
        "roles": list(claims.roles),
        "sections": list(claims.sections),
        "aud": _AUDIENCE,
        "iss": settings.platform_domain,
        "iat": issued,
        "exp": issued + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=_ALGORITHM)


def decode_access_token(token: str) -> AccessClaims | None:
    """Return the claims, or None if the token is expired, forged or malformed."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[_ALGORITHM],  # never trust the token's own "alg" header
            audience=_AUDIENCE,
            issuer=settings.platform_domain,
            options={"require": ["sub", "lab", "sid", "exp", "iat", "aud", "iss"]},
        )
        return AccessClaims(
            user_id=UUID(payload["sub"]),
            lab_id=UUID(payload["lab"]),
            session_id=UUID(payload["sid"]),
            roles=tuple(payload.get("roles", [])),
            sections=tuple(payload.get("sections", [])),
        )
    except (jwt.PyJWTError, ValueError, KeyError):
        return None


# ── 2FA challenge: proves the password step passed, for 5 minutes ────────
# Its own audience, so it can never open a lab API or the console's code step, and
# it names the lab, so it is refused at any other lab's address (decision 024).
_MFA_AUDIENCE = "lab-mfa"
MFA_CHALLENGE_MINUTES = 5


@dataclass(frozen=True)
class LabMfaChallenge:
    user_id: UUID
    lab_id: UUID
    # Set only during first-time setup: the new secret, ENCRYPTED, until confirmed.
    pending_secret_enc: str | None


def create_lab_mfa_challenge(
    user_id: UUID, lab_id: UUID, pending_secret_enc: str | None = None
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, object] = {
        "sub": str(user_id),
        "lab": str(lab_id),
        "aud": _MFA_AUDIENCE,
        "iss": settings.platform_domain,
        "iat": now,
        "exp": now + timedelta(minutes=MFA_CHALLENGE_MINUTES),
    }
    if pending_secret_enc is not None:
        payload["pse"] = pending_secret_enc
    return jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=_ALGORITHM)


def decode_lab_mfa_challenge(token: str) -> LabMfaChallenge | None:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[_ALGORITHM],
            audience=_MFA_AUDIENCE,
            issuer=settings.platform_domain,
            options={"require": ["sub", "lab", "exp", "iat", "aud", "iss"]},
        )
        return LabMfaChallenge(
            user_id=UUID(payload["sub"]),
            lab_id=UUID(payload["lab"]),
            pending_secret_enc=payload.get("pse"),
        )
    except (jwt.PyJWTError, ValueError, KeyError):
        return None


# ── Refresh tokens: random, stored only as a hash ────────────────────────
def new_refresh_token() -> tuple[str, str]:
    """Return (token for the cookie, hash for the database)."""
    token = secrets.token_urlsafe(32)  # 256 bits
    return token, hash_token(token)


def hash_token(token: str) -> str:
    # SHA-256 is right here (not Argon2): the token is 256 random bits, so there is
    # nothing to brute-force, and the lookup must be an exact, indexed match.
    return hashlib.sha256(token.encode()).hexdigest()


# ── Patient result link: proves the phone digits were right, for 15 minutes ─
# Its own audience, so it opens one link's results and nothing else (decision 043).
_RESULT_AUDIENCE = "result-link"
RESULT_GRANT_MINUTES = 15


@dataclass(frozen=True)
class ResultGrant:
    link_id: UUID
    lab_id: UUID


def create_result_grant(link_id: UUID, lab_id: UUID) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, object] = {
        "sub": str(link_id),
        "lab": str(lab_id),
        "aud": _RESULT_AUDIENCE,
        "iss": settings.platform_domain,
        "iat": now,
        "exp": now + timedelta(minutes=RESULT_GRANT_MINUTES),
    }
    return jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=_ALGORITHM)


def decode_result_grant(token: str) -> ResultGrant | None:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[_ALGORITHM],
            audience=_RESULT_AUDIENCE,
            issuer=settings.platform_domain,
            options={"require": ["sub", "lab", "exp", "iat", "aud", "iss"]},
        )
        return ResultGrant(link_id=UUID(payload["sub"]), lab_id=UUID(payload["lab"]))
    except (jwt.PyJWTError, ValueError, KeyError):
        return None
