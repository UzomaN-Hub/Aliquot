"""Auth: sign in (two steps for Managers and Chief Scientists), refresh, sign out
(ARCHITECTURE.md §9, decisions 013 and 024).

The lab comes from the sign-in page's address only at sign-in and refresh, where no
token exists yet. It is checked against the database (the refresh token must belong
to that lab under RLS). Every other request takes `lab_id` from the signed token.
"""

import hashlib
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.config import get_settings
from app.core.db import lab_transaction, set_current_lab, transaction
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.platform_security import (
    RECOVERY_CODE_COUNT,
    decrypt_secret,
    encrypt_secret,
    new_recovery_code,
    new_totp_secret,
    normalise_recovery_code,
    totp_provisioning,
    verify_totp,
)
from app.core.security import (
    AccessClaims,
    check_password,
    create_access_token,
    create_lab_mfa_challenge,
    decode_lab_mfa_challenge,
    hash_token,
    make_password_hash,
    new_refresh_token,
    password_needs_rehash,
    password_slot,
)
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.auth import repository
from app.modules.auth.models import AuthSession, AuthToken, RecoveryCode, TokenPurpose
from app.modules.staff import service as staff
from app.modules.staff.service import StaffAccount, TwoStepState
from app.modules.tenants import service as tenants
from app.modules.tenants.service import PublicLab


@dataclass(frozen=True)
class ClientInfo:
    ip: str | None
    user_agent: str | None


@dataclass(frozen=True)
class SignedIn:
    access_token: str
    expires_in_seconds: int
    refresh_token: str
    refresh_expires_at: datetime
    account: StaffAccount
    lab: PublicLab
    # Two-step sign-in only (decision 024): the new set when this code turned 2FA on,
    # or how many are left after signing in with one.
    recovery_codes: tuple[str, ...] | None = None
    recovery_codes_left: int | None = None


@dataclass(frozen=True)
class TotpSetupInfo:
    secret: str
    otpauth_uri: str
    qr_image: str


@dataclass(frozen=True)
class TwoStep:
    """The password was right; a code comes next. No tokens exist yet."""

    step: Literal["verify", "setup"]
    challenge: str
    setup: TotpSetupInfo | None = None


MAX_CODE_ATTEMPTS = 5
LOCK_MINUTES = 15

# Sign-in rate limits (ARCHITECTURE.md §9, decision 026): wrong passwords in 10 minutes
# for one email from one IP, and for one IP across all emails (someone trying one
# password on many accounts). Both per lab.
SIGN_IN_WINDOW_MINUTES = 10
MAX_FAILED_PER_EMAIL_AND_IP = 5
MAX_FAILED_PER_IP = 20


def invalid_credentials() -> AppError:
    return AppError(
        401,
        "invalid_credentials",
        "That email and password don't match. Try again or reset your password.",
    )


def session_ended() -> AppError:
    return AppError(401, "session_ended", "Your session has ended. Sign in again.")


def challenge_expired() -> AppError:
    return AppError(401, "challenge_expired", "Sign-in took too long. Start again.")


def code_invalid() -> AppError:
    return AppError(
        401,
        "code_invalid",
        "That code didn't work. Check the time on your phone and try the newest code.",
        "code",
    )


def recovery_code_invalid() -> AppError:
    return AppError(
        401,
        "recovery_code_invalid",
        "That recovery code didn't work. Check it, or use one you haven't used before.",
        "recovery_code",
    )


def too_many_sign_ins() -> AppError:
    return AppError(
        429,
        "too_many_sign_in_attempts",
        f"Too many sign-in attempts. Wait up to {SIGN_IN_WINDOW_MINUTES} minutes and try "
        "again, or ask your lab manager for help.",
    )


def too_many_attempts() -> AppError:
    return AppError(
        429, "too_many_attempts", f"Too many wrong tries. Try again in {LOCK_MINUTES} minutes."
    )


async def _issue(
    session: AsyncSession,
    *,
    lab: PublicLab,
    account: StaffAccount,
    family_id: UUID,
    expires_at: datetime,
    now: datetime,
    client: ClientInfo,
) -> tuple[AuthSession, SignedIn]:
    token, token_hash = new_refresh_token()
    row = await repository.add_session(
        session,
        AuthSession(
            id=uuid7(),
            lab_id=lab.id,
            user_id=account.id,
            family_id=family_id,
            refresh_token_hash=token_hash,
            user_agent=client.user_agent,
            ip=client.ip,
            last_used_at=now,
            expires_at=expires_at,
        ),
    )
    claims = AccessClaims(
        user_id=account.id,
        lab_id=lab.id,
        session_id=row.id,
        roles=tuple(account.roles),
        sections=tuple(account.sections),
    )
    signed_in = SignedIn(
        access_token=create_access_token(claims, now),
        expires_in_seconds=get_settings().access_token_minutes * 60,
        refresh_token=token,
        refresh_expires_at=expires_at,
        account=account,
        lab=lab,
    )
    return row, signed_in


# ── Sign-in rate limits (decision 026) ───────────────────────────────────
def _limit_keys(lab_slug: str, email: str, ip: str | None) -> tuple[str, str]:
    """(email + IP key, IP key). The email is hashed: keys may show up in Redis tools."""
    email_hash = hashlib.sha256(email.encode()).hexdigest()[:32]
    where = ip or "unknown"
    return f"signin:{lab_slug}:{email_hash}:{where}", f"signin:{lab_slug}:ip:{where}"


async def _over_limit_in_redis(keys: tuple[str, str]) -> bool | None:
    """True or False from Redis, or None when Redis can't answer."""
    try:
        per_email, per_ip = await rate_limit.counts(*keys)
    except rate_limit.LimiterUnavailable:
        return None
    return per_email >= MAX_FAILED_PER_EMAIL_AND_IP or per_ip >= MAX_FAILED_PER_IP


async def _over_limit_in_database(
    session: AsyncSession, email: str, ip: str | None, now: datetime
) -> bool:
    """The backup when Redis is down: the audit log already holds every failed sign-in."""
    since = now - timedelta(minutes=SIGN_IN_WINDOW_MINUTES)
    failed = "auth.sign_in_failed"
    if await audit.count_since(session, action=failed, ip=ip, since=since) >= MAX_FAILED_PER_IP:
        return True
    per_email = await audit.count_since(session, action=failed, ip=ip, since=since, email=email)
    return per_email >= MAX_FAILED_PER_EMAIL_AND_IP


async def _record_in_redis(keys: tuple[str, str], *, failed: bool) -> None:
    try:
        if failed:
            await rate_limit.hit(SIGN_IN_WINDOW_MINUTES * 60, *keys)
        else:
            await rate_limit.clear(keys[0])  # a right password resets that email's count
    except rate_limit.LimiterUnavailable:
        pass  # the audit log has the attempt, and the database count covers it


async def sign_in(
    lab_slug: str, email: str, password: str, client: ClientInfo
) -> SignedIn | TwoStep:
    """Step 1. Staff who need 2FA get a challenge for step 2 instead of a session.

    Rate limits come first, before the slow password check: in Redis without touching
    the database at all, or, if Redis is down, from the audit log (decision 026)."""
    now = datetime.now(UTC)
    normalised = staff.normalise_email(email)
    keys = _limit_keys(lab_slug, normalised, client.ip)
    over_limit = await _over_limit_in_redis(keys)
    if over_limit:
        raise too_many_sign_ins()

    result: SignedIn | TwoStep | None = None
    blocked = False
    # The slot first, then the transaction: a sign-in waiting its turn holds no
    # database connection, and a storm gets quick 429s (decision 067).
    async with password_slot(), transaction() as session:
        lab = await tenants.find_active_lab(session, lab_slug)
        await set_current_lab(session, lab.id)
        if over_limit is None:
            blocked = await _over_limit_in_database(session, normalised, client.ip, now)
        if blocked:
            # Recorded (the database is answering anyway), then refused after commit.
            await audit.record(
                session,
                lab_id=lab.id,
                actor_type=ActorType.SYSTEM,
                actor_id=None,
                action="auth.sign_in_blocked",
                entity="user",
                entity_id=None,
                after={"email": normalised},
                ip=client.ip,
            )
        else:
            result = await _check_password(session, lab, normalised, password, now, client)

    if blocked:
        raise too_many_sign_ins()
    if over_limit is not None:  # Redis answered a moment ago: keep its count current
        await _record_in_redis(keys, failed=result is None)
    if result is None:
        raise invalid_credentials()
    return result


async def _check_password(
    session: AsyncSession,
    lab: PublicLab,
    email: str,
    password: str,
    now: datetime,
    client: ClientInfo,
) -> SignedIn | TwoStep | None:
    """The session, the 2FA step, or None for a wrong password (audited either way)."""
    account = await staff.find_account_by_email(session, email)
    usable = account is not None and account.is_active and account.password_hash is not None
    # Always run the slow hash check, even for unknown emails (timing stays equal).
    password_ok = await check_password(
        account.password_hash if account and usable else None, password
    )

    if account is not None and usable and password_ok and account.needs_two_step:
        if password_needs_rehash(account.password_hash or ""):
            await staff.update_password_hash(
                session, account.id, await make_password_hash(password)
            )
        return _two_step(account, lab)

    if account is not None and usable and password_ok:
        expires_at = now + timedelta(days=get_settings().refresh_token_days)
        row, signed_in = await _issue(
            session,
            lab=lab,
            account=account,
            family_id=uuid7(),
            expires_at=expires_at,
            now=now,
            client=client,
        )
        stored_hash = account.password_hash or ""
        rehash = await make_password_hash(password) if password_needs_rehash(stored_hash) else None
        await staff.record_sign_in(session, account.id, now, rehash)
        await audit.record(
            session,
            lab_id=lab.id,
            actor_type=ActorType.USER,
            actor_id=account.id,
            action="auth.sign_in",
            entity="session",
            entity_id=row.id,
            ip=client.ip,
        )
        return signed_in

    # Committed with the transaction even though sign-in fails: these entries are
    # what the database rate limit counts when Redis is down.
    await audit.record(
        session,
        lab_id=lab.id,
        actor_type=ActorType.USER if account else ActorType.SYSTEM,
        actor_id=account.id if account else None,
        action="auth.sign_in_failed",
        entity="user",
        entity_id=account.id if account else None,
        after={"email": email},
        ip=client.ip,
    )
    return None


# ── Two-step sign-in (decision 024) ──────────────────────────────────────
def _two_step(account: StaffAccount, lab: PublicLab) -> TwoStep:
    if account.two_step_on:
        return TwoStep(step="verify", challenge=create_lab_mfa_challenge(account.id, lab.id))
    # First time: the new secret rides, encrypted, inside the challenge. Nothing is
    # saved until a code from the phone proves it was scanned.
    secret = new_totp_secret()
    uri, image = totp_provisioning(secret, account.email, issuer=lab.name)
    return TwoStep(
        step="setup",
        challenge=create_lab_mfa_challenge(account.id, lab.id, encrypt_secret(secret)),
        setup=TotpSetupInfo(secret=secret, otpauth_uri=uri, qr_image=image),
    )


async def _open_challenge(
    session: AsyncSession, lab_slug: str, challenge: str, now: datetime
) -> tuple[PublicLab, UUID, str | None, TwoStepState]:
    """Check the challenge belongs to this lab, then lock the person's row so two code
    checks run one after the other (the try count and the used step can't race)."""
    claim = decode_lab_mfa_challenge(challenge)
    if claim is None:
        raise challenge_expired()
    lab = await tenants.find_active_lab(session, lab_slug)
    if lab.id != claim.lab_id:
        raise challenge_expired()  # a challenge from another lab's sign-in page
    await set_current_lab(session, lab.id)
    state = await staff.lock_two_step(session, claim.user_id)
    if state is None or not state.is_active:
        raise challenge_expired()
    if state.locked_until is not None and state.locked_until > now:
        raise too_many_attempts()
    return lab, claim.user_id, claim.pending_secret_enc, state


async def _wrong_code(
    session: AsyncSession,
    *,
    lab_id: UUID,
    user_id: UUID,
    state: TwoStepState,
    now: datetime,
    client: ClientInfo,
    action: str,
) -> AppError:
    """Count a wrong code (authenticator or recovery). The caller lets the transaction
    commit and raises afterwards, so the count survives the failed request. Five in a
    row lock code entry for 15 minutes."""
    failed = state.failed_attempts + 1
    locked_until: datetime | None = None
    error = code_invalid()
    if failed >= MAX_CODE_ATTEMPTS:
        failed, locked_until, error = 0, now + timedelta(minutes=LOCK_MINUTES), too_many_attempts()
    await staff.record_two_step_failure(
        session, user_id, failed_attempts=failed, locked_until=locked_until
    )
    await audit.record(
        session,
        lab_id=lab_id,
        actor_type=ActorType.USER,
        actor_id=user_id,
        action=action,
        entity="user",
        entity_id=user_id,
        ip=client.ip,
    )
    return error


async def _new_recovery_codes(
    session: AsyncSession, lab_id: UUID, user_id: UUID, now: datetime
) -> tuple[str, ...]:
    """Ten single-use codes, stored hashed. Any older unused set stops working."""
    await repository.revoke_recovery_codes(session, user_id, now)
    codes = tuple(new_recovery_code() for _ in range(RECOVERY_CODE_COUNT))
    await repository.add_recovery_codes(
        session,
        [
            RecoveryCode(
                id=uuid7(),
                lab_id=lab_id,
                user_id=user_id,
                code_hash=hash_token(normalise_recovery_code(code) or ""),
                created_at=now,
            )
            for code in codes
        ],
    )
    return codes


async def _finish_sign_in(
    session: AsyncSession,
    *,
    lab: PublicLab,
    user_id: UUID,
    now: datetime,
    client: ClientInfo,
    action: str,
    audit_after: dict[str, object] | None = None,
) -> SignedIn:
    account = await staff.get_account(session, user_id)
    if account is None or not account.is_active:
        raise challenge_expired()
    expires_at = now + timedelta(days=get_settings().refresh_token_days)
    row, signed_in = await _issue(
        session,
        lab=lab,
        account=account,
        family_id=uuid7(),
        expires_at=expires_at,
        now=now,
        client=client,
    )
    await audit.record(
        session,
        lab_id=lab.id,
        actor_type=ActorType.USER,
        actor_id=account.id,
        action=action,
        entity="session",
        entity_id=row.id,
        after=audit_after,
        ip=client.ip,
    )
    return signed_in


async def verify(lab_slug: str, challenge: str, code: str, client: ClientInfo) -> SignedIn:
    """Step 2: the 6-digit code. The first time, it also turns 2FA on and hands out
    recovery codes, shown once."""
    now = datetime.now(UTC)
    outcome: SignedIn | AppError = code_invalid()

    async with transaction() as session:
        lab, user_id, pending_secret_enc, state = await _open_challenge(
            session, lab_slug, challenge, now
        )
        setting_up = pending_secret_enc is not None
        if setting_up and state.secret_enc is not None:
            raise challenge_expired()  # 2FA was turned on meanwhile: start again
        secret_enc = pending_secret_enc if setting_up else state.secret_enc
        secret = decrypt_secret(secret_enc) if secret_enc else None
        step = verify_totp(secret, code, state.last_step) if secret else None

        if step is None:
            outcome = await _wrong_code(
                session,
                lab_id=lab.id,
                user_id=user_id,
                state=state,
                now=now,
                client=client,
                action="auth.code_failed",
            )
        else:
            await staff.record_two_step_success(
                session,
                user_id,
                at=now,
                step=step,
                new_secret_enc=secret_enc if setting_up else None,
            )
            codes = await _new_recovery_codes(session, lab.id, user_id, now) if setting_up else None
            signed_in = await _finish_sign_in(
                session,
                lab=lab,
                user_id=user_id,
                now=now,
                client=client,
                action="auth.2fa_enabled" if setting_up else "auth.sign_in",
                audit_after={"recovery_codes": len(codes)} if codes else None,
            )
            outcome = replace(signed_in, recovery_codes=codes)

    if isinstance(outcome, AppError):
        raise outcome
    return outcome


async def verify_recovery(
    lab_slug: str, challenge: str, recovery_code: str, client: ClientInfo
) -> SignedIn:
    """Step 2 without the phone: one recovery code, used once. Wrong codes count toward
    the same 5-try lock as authenticator codes."""
    now = datetime.now(UTC)
    outcome: SignedIn | AppError = recovery_code_invalid()

    async with transaction() as session:
        lab, user_id, pending_secret_enc, state = await _open_challenge(
            session, lab_slug, challenge, now
        )
        if pending_secret_enc is not None or state.secret_enc is None:
            raise challenge_expired()  # no recovery codes exist before 2FA is on
        normalised = normalise_recovery_code(recovery_code)
        row = (
            await repository.get_usable_recovery_code(session, user_id, hash_token(normalised))
            if normalised
            else None
        )
        if row is None:
            error = await _wrong_code(
                session,
                lab_id=lab.id,
                user_id=user_id,
                state=state,
                now=now,
                client=client,
                action="auth.recovery_code_failed",
            )
            outcome = recovery_code_invalid() if error.code == "code_invalid" else error
        else:
            row.used_at = now
            await staff.record_two_step_success(session, user_id, at=now, step=None)
            left = await repository.count_usable_recovery_codes(session, user_id)
            signed_in = await _finish_sign_in(
                session,
                lab=lab,
                user_id=user_id,
                now=now,
                client=client,
                action="auth.sign_in_recovery_code",
                audit_after={"recovery_codes_left": left},
            )
            outcome = replace(signed_in, recovery_codes_left=left)

    if isinstance(outcome, AppError):
        raise outcome
    return outcome


# Activity is written at most once a minute: a busy screen makes many requests, and
# a minute's slack on a 15-minute limit doesn't matter.
ACTIVITY_RECORD_EVERY = timedelta(minutes=1)


def _expired(row: AuthSession, now: datetime) -> bool:
    """Past the 7-day cap, or idle longer than the limit (15 minutes, decision 030)."""
    idle_limit = timedelta(minutes=get_settings().session_idle_minutes)
    return now >= row.expires_at or now - row.last_used_at > idle_limit


async def refresh(lab_slug: str, refresh_token: str, client: ClientInfo) -> SignedIn:
    """Swap a refresh token for a new pair. The old one stops working at once."""
    now = datetime.now(UTC)
    result: SignedIn | None = None

    async with transaction() as session:
        lab = await tenants.find_active_lab(session, lab_slug)
        await set_current_lab(session, lab.id)
        current = await repository.get_by_token_hash(session, hash_token(refresh_token))

        if current is None:
            pass
        elif current.revoked_at is not None:
            if current.replaced_by is not None:
                # An already-rotated token came back: someone has a copy. End the
                # whole family so neither the thief nor the victim keeps a session.
                await repository.revoke_family(session, current.family_id, now)
                await audit.record(
                    session,
                    lab_id=lab.id,
                    actor_type=ActorType.SYSTEM,
                    actor_id=None,
                    action="auth.refresh_token_reused",
                    entity="session",
                    entity_id=current.id,
                    ip=client.ip,
                )
        elif _expired(current, now):
            current.revoked_at = now
        else:
            account = await staff.get_account(session, current.user_id)
            if account is not None and account.is_active:
                row, result = await _issue(
                    session,
                    lab=lab,
                    account=account,
                    family_id=current.family_id,
                    expires_at=current.expires_at,  # rotation never extends the 7 days
                    now=now,
                    client=client,
                )
                current.revoked_at = now
                current.replaced_by = row.id
            else:
                current.revoked_at = now

    if result is None:
        raise session_ended()
    return result


async def sign_out(lab_slug: str, refresh_token: str | None, client: ClientInfo) -> None:
    """End this device's session. Always succeeds from the caller's point of view."""
    if not refresh_token:
        return
    try:
        async with transaction() as session:
            lab = await tenants.find_public_lab(session, lab_slug)
            await set_current_lab(session, lab.id)
            current = await repository.get_by_token_hash(session, hash_token(refresh_token))
            if current is None or current.revoked_at is not None:
                return
            now = datetime.now(UTC)
            await repository.revoke_family(session, current.family_id, now)
            await audit.record(
                session,
                lab_id=lab.id,
                actor_type=ActorType.USER,
                actor_id=current.user_id,
                action="auth.sign_out",
                entity="session",
                entity_id=current.id,
                ip=client.ip,
            )
    except AppError:
        return  # unknown lab: nothing to sign out of


async def require_live_session(claims: AccessClaims, *, record_activity: bool = True) -> None:
    """Every signed-in request passes through here (decision 025). A token is honoured
    only while its session is live, its person is active and its lab is active, so
    signing someone out, deactivating them or suspending the lab takes effect on the
    very next request, not when the 15-minute token runs out. It also enforces the idle
    limit on every request, and records activity so working never counts as idle.

    The live stream re-checks with record_activity=False: an open worklist alone must
    not keep a shared computer signed in (decision 036)."""
    now = datetime.now(UTC)
    async with lab_transaction(claims.lab_id) as session:
        row = await repository.get_live_session(session, claims.session_id, claims.user_id)
        if row is not None and _expired(row, now):
            # Idle too long (decision 030): end the whole device session, so the
            # refresh cookie can't bring it back either.
            await repository.revoke_family(session, row.family_id, now)
            row = None
        live = (
            row is not None
            and await staff.is_active(session, claims.user_id)
            and await tenants.is_lab_active(session, claims.lab_id)
        )
        if (
            record_activity
            and live
            and row is not None
            and now - row.last_used_at > ACTIVITY_RECORD_EVERY
        ):
            await repository.touch_session(session, row.id, now)
    if not live:
        raise session_ended()


async def get_me(claims: AccessClaims) -> StaffAccount:
    async with lab_transaction(claims.lab_id) as session:
        account = await staff.get_account(session, claims.user_id)
    if account is None or not account.is_active:
        raise session_ended()
    return account


# ── Invite and reset links (FLOWS.md §1, §10) ─────────────────────────────
INVITE_HOURS = 72
MIN_PASSWORD_LENGTH = 12


def link_invalid() -> AppError:
    return AppError(
        400,
        "link_invalid",
        "This link has expired or was already used. Ask your lab manager for a new one.",
    )


def link_url(lab_slug: str, token: str) -> str:
    # The token rides in the #fragment: browsers never send it to any server, so it
    # can't land in access logs, proxies or Referer headers. The page reads it locally.
    return f"{get_settings().public_web_url}/l/{lab_slug}/set-password#token={token}"


async def create_invite(
    session: AsyncSession, *, lab_id: UUID, lab_slug: str, user_id: UUID
) -> str:
    """A single-use, 72-hour invite link. Called inside the caller's transaction."""
    token, token_hash = new_refresh_token()  # 256 random bits, stored hashed
    await repository.insert_token(
        session,
        lab_id=lab_id,
        user_id=user_id,
        purpose=TokenPurpose.INVITE,
        token_hash=token_hash,
        expires_at=datetime.now(UTC) + timedelta(hours=INVITE_HOURS),
    )
    return link_url(lab_slug, token)


@dataclass(frozen=True)
class LinkInfo:
    purpose: TokenPurpose
    full_name: str
    email: str
    lab_name: str


async def _usable_token(session: AsyncSession, token: str) -> AuthToken:
    row = await repository.get_token_by_hash(session, hash_token(token))
    if row is None or row.used_at is not None or row.expires_at <= datetime.now(UTC):
        raise link_invalid()
    return row


async def check_link(lab_slug: str, token: str) -> LinkInfo:
    async with transaction() as session:
        lab = await tenants.find_active_lab(session, lab_slug)
        await set_current_lab(session, lab.id)
        row = await _usable_token(session, token)
        account = await staff.get_account(session, row.user_id)
        if account is None:
            raise link_invalid()
        return LinkInfo(
            purpose=row.purpose, full_name=account.full_name, email=account.email, lab_name=lab.name
        )


async def set_password(lab_slug: str, token: str, password: str, client: ClientInfo) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AppError(
            422,
            "password_too_short",
            f"Use at least {MIN_PASSWORD_LENGTH} characters. A short sentence works well.",
            "password",
        )
    async with transaction() as session:
        lab = await tenants.find_active_lab(session, lab_slug)
        await set_current_lab(session, lab.id)
        row = await _usable_token(session, token)
        account = await staff.get_account(session, row.user_id)
        if account is None:
            raise link_invalid()
        if password.strip().lower() == account.email:
            raise AppError(
                422, "password_is_email", "Choose a password that isn't your email.", "password"
            )
        now = datetime.now(UTC)
        await staff.activate(session, account.id, await make_password_hash(password))
        row.used_at = now
        await audit.record(
            session,
            lab_id=lab.id,
            actor_type=ActorType.USER,
            actor_id=account.id,
            action=f"auth.password_set.{row.purpose.value}",
            entity="user",
            entity_id=account.id,
            ip=client.ip,
        )


# ── Used by staff management (FLOWS.md §11, decision 025) ────────────────
async def end_all_sessions(session: AsyncSession, user_id: UUID) -> int:
    """Sign someone out on every device. Their open tabs fail on the next request."""
    return await repository.revoke_user_sessions(session, user_id, datetime.now(UTC))


async def cancel_ways_in(session: AsyncSession, user_id: UUID) -> None:
    """Unused invite/reset links and recovery codes stop working. Nothing is deleted."""
    now = datetime.now(UTC)
    await repository.expire_open_tokens(session, user_id, now)
    await repository.revoke_recovery_codes(session, user_id, now)


# ── Step-up: the code again before a sensitive action (decision 060) ─────
async def confirm_code(
    session: AsyncSession, claims: AccessClaims, code: str, client: ClientInfo
) -> AppError | None:
    """The signed-in person's own authenticator code, asked again before something
    sensitive (generating or downloading a lab statement). Same rules as sign-in: a
    code works once, and five wrong ones lock code entry for 15 minutes.

    Returns the error to raise, or None. The caller lets its transaction commit before
    raising, so a wrong try is counted even though the request fails."""
    now = datetime.now(UTC)
    state = await staff.lock_two_step(session, claims.user_id)
    if state is None or not state.is_active:
        return AppError(403, "forbidden", "Your account can't do this.")
    if state.secret_enc is None:
        return AppError(
            409, "two_step_off", "Turn on two-step sign-in first: this needs your authenticator."
        )
    if state.locked_until is not None and state.locked_until > now:
        return too_many_attempts()
    secret = decrypt_secret(state.secret_enc)
    step = verify_totp(secret, code, state.last_step) if secret else None
    if step is None:
        return await _wrong_code(
            session,
            lab_id=claims.lab_id,
            user_id=claims.user_id,
            state=state,
            now=now,
            client=client,
            action="auth.code_failed",
        )
    await staff.record_two_step_success(session, claims.user_id, at=now, step=step)
    return None
