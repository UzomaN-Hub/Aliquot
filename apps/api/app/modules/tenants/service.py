"""Tenants: finding a lab by its public address."""

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import images, storage
from app.core.db import lab_transaction, transaction
from app.core.enums import LabStatus, Section
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.idempotency import service as idempotency
from app.modules.idempotency.service import request_hash
from app.modules.tenants import repository
from app.modules.tenants.models import Lab
from app.modules.tenants.repository import PublicLab as PublicLab  # re-exported
from app.modules.tenants.schemas import (
    LabSettingsOut,
    LabSettingsUpdate,
    LandingContent,
    LandingOut,
    PublicLanding,
    Signatory,
)

if TYPE_CHECKING:
    from app.modules.auth.service import ClientInfo

_SLUG = re.compile(r"^[a-z0-9]([a-z0-9-]{0,38}[a-z0-9])?$")


def lab_not_found() -> AppError:
    return AppError(404, "lab_not_found", "We can't find this lab. Check the address.")


def lab_unavailable() -> AppError:
    return AppError(
        403, "lab_unavailable", "This lab is unavailable right now. Contact the lab for help."
    )


async def find_public_lab(session: AsyncSession, slug: str) -> PublicLab:
    """The lab at this address, whatever its status. Raises lab_not_found."""
    if not _SLUG.match(slug):
        raise lab_not_found()
    lab = await repository.get_public_lab_by_slug(session, slug)
    if lab is None:
        raise lab_not_found()
    return lab


async def find_active_lab(session: AsyncSession, slug: str) -> PublicLab:
    """The lab at this address if staff may sign in to it (FLOWS.md §1: suspended or
    closed → no)."""
    lab = await find_public_lab(session, slug)
    if lab.status is not LabStatus.ACTIVE:
        raise lab_unavailable()
    return lab


async def get_branding(slug: str) -> PublicLab:
    async with transaction() as session:
        return await find_public_lab(session, slug)


# ── Console side (called by the platform module inside platform_transaction) ─
# Addresses that would clash with the platform's own pages once labs move to
# subdomains (TENANT_MODE=subdomain).
RESERVED_SLUGS = frozenset(
    {"admin", "api", "app", "assets", "console", "docs", "help", "mail", "static", "status", "www"}
)


@dataclass(frozen=True)
class LabSummary:
    id: UUID
    name: str
    slug: str
    status: LabStatus
    staff_count: int
    created_at: datetime
    suspended_at: datetime | None
    closed_at: datetime | None


@dataclass(frozen=True)
class LabDetail:
    id: UUID
    name: str
    slug: str
    status: LabStatus
    legal_name: str | None
    address: str | None
    phone: str | None
    email: str | None
    timezone: str
    sections: tuple[Section, ...]
    staff_count: int
    created_at: datetime
    suspended_at: datetime | None
    closed_at: datetime | None


@dataclass(frozen=True)
class NewLab:
    name: str
    slug: str
    legal_name: str | None
    address: str | None
    phone: str | None
    email: str | None
    timezone: str
    sections: tuple[Section, ...]


EDITABLE_FIELDS = ("name", "legal_name", "address", "phone", "email", "timezone")


def _detail(lab: Lab, sections: list[Section], staff: int) -> LabDetail:
    return LabDetail(
        id=lab.id,
        name=lab.name,
        slug=lab.slug,
        status=lab.status,
        legal_name=lab.legal_name,
        address=lab.address,
        phone=lab.phone,
        email=lab.email,
        timezone=lab.timezone,
        sections=tuple(sections),
        staff_count=staff,
        created_at=lab.created_at,
        suspended_at=lab.suspended_at,
        closed_at=lab.closed_at,
    )


def _check_timezone(timezone: str) -> None:
    try:
        ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise AppError(
            422, "invalid_timezone", "Choose a timezone from the list.", "timezone"
        ) from error


async def list_labs_for_console(session: AsyncSession) -> list[LabSummary]:
    counts = await repository.staff_counts(session)
    return [
        LabSummary(
            id=lab.id,
            name=lab.name,
            slug=lab.slug,
            status=lab.status,
            staff_count=counts.get(lab.id, 0),
            created_at=lab.created_at,
            suspended_at=lab.suspended_at,
            closed_at=lab.closed_at,
        )
        for lab in await repository.list_labs(session)
    ]


async def get_lab_for_console(
    session: AsyncSession, lab_id: UUID, *, lock: bool = False
) -> LabDetail:
    lab = await repository.get_lab(session, lab_id, lock=lock)
    if lab is None:
        raise lab_not_found()
    counts = await repository.staff_counts(session)
    return _detail(lab, await repository.get_sections(session, lab.id), counts.get(lab.id, 0))


async def create_lab(session: AsyncSession, new: NewLab) -> LabDetail:
    slug = new.slug.strip().lower()
    if not _SLUG.match(slug):
        raise AppError(
            422,
            "invalid_slug",
            "Use 1 to 40 lowercase letters, numbers or hyphens, starting and ending with a "
            "letter or number.",
            "slug",
        )
    if slug in RESERVED_SLUGS:
        raise AppError(422, "slug_reserved", "That address is reserved. Choose another.", "slug")
    if not new.sections:
        raise AppError(422, "no_sections", "Choose at least one section.", "sections")
    _check_timezone(new.timezone)

    lab = Lab(
        id=uuid7(),
        name=new.name.strip(),
        slug=slug,
        legal_name=new.legal_name,
        address=new.address,
        phone=new.phone,
        email=new.email,
        timezone=new.timezone,
    )
    try:
        async with session.begin_nested():  # a clash rolls back only this step
            await repository.add_lab(session, lab, sorted(set(new.sections)))
    except IntegrityError as error:
        raise AppError(
            409,
            "slug_taken",
            f"The address {slug} belongs to another lab. Addresses are never reused, "
            "even after a lab closes: choose another.",
            "slug",
        ) from error
    return await get_lab_for_console(session, lab.id)


async def update_lab(
    session: AsyncSession, lab_id: UUID, changes: dict[str, str | None]
) -> tuple[dict[str, str | None], LabDetail]:
    """Apply branding changes. Returns (previous values of the changed fields, new detail)."""
    lab = await repository.get_lab(session, lab_id, lock=True)
    if lab is None:
        raise lab_not_found()
    if lab.status is LabStatus.CLOSED:
        raise lab_closed()
    if "timezone" in changes and changes["timezone"] is not None:
        _check_timezone(changes["timezone"])
    if "name" in changes and not (changes["name"] or "").strip():
        raise AppError(422, "validation_error", "Enter the lab's name.", "name")

    before: dict[str, str | None] = {}
    for field, value in changes.items():
        if field not in EDITABLE_FIELDS or getattr(lab, field) == value:
            continue
        before[field] = getattr(lab, field)
        setattr(lab, field, value)
    await session.flush()
    return before, await get_lab_for_console(session, lab_id)


# ── A lab's life (FLOWS.md §1, decision 034) ─────────────────────────────
# Suspend is temporary (an unpaid bill); close is the end (the lab stops using the
# platform). Neither deletes anything, and a closed lab keeps its address forever.
type LabAction = Literal["suspend", "reactivate", "close", "reopen"]

LAB_ACTIONS: dict[LabAction, tuple[frozenset[LabStatus], LabStatus]] = {
    "suspend": (frozenset({LabStatus.ACTIVE}), LabStatus.SUSPENDED),
    "reactivate": (frozenset({LabStatus.SUSPENDED}), LabStatus.ACTIVE),
    "close": (frozenset({LabStatus.ACTIVE, LabStatus.SUSPENDED}), LabStatus.CLOSED),
    "reopen": (frozenset({LabStatus.CLOSED}), LabStatus.ACTIVE),
}


def lab_closed() -> AppError:
    return AppError(409, "lab_closed", "This lab is closed. Reopen it first.")


async def change_lab_status(
    session: AsyncSession, lab_id: UUID, action: LabAction, *, confirm_slug: str | None = None
) -> LabDetail:
    """Move a lab along its life. Closing asks for the lab's address, typed out, so a
    lab is never closed by a slip of the mouse."""
    lab = await repository.get_lab(session, lab_id, lock=True)
    if lab is None:
        raise lab_not_found()
    allowed_from, target = LAB_ACTIONS[action]
    if lab.status is target:
        raise AppError(409, "no_change", f"This lab is already {target.value}.")
    if lab.status not in allowed_from:
        if lab.status is LabStatus.CLOSED:
            raise lab_closed()
        raise AppError(409, "no_change", "This lab isn't closed.")
    if action == "close" and (confirm_slug or "").strip().lower() != lab.slug:
        raise AppError(422, "confirm_mismatch", f"Type {lab.slug} to confirm.", "confirm_slug")
    now = datetime.now(UTC)
    lab.status = target
    lab.suspended_at = now if target is LabStatus.SUSPENDED else None
    lab.closed_at = now if target is LabStatus.CLOSED else None
    await session.flush()
    return await get_lab_for_console(session, lab_id)


async def is_lab_active(session: AsyncSession, lab_id: UUID) -> bool:
    """Inside a lab transaction: is the signed-in lab still active? Suspending a lab
    then stops its staff on their very next request (FLOWS.md §1)."""
    lab = await repository.get_lab(session, lab_id)
    return lab is not None and lab.status is LabStatus.ACTIVE


async def enabled_sections(session: AsyncSession, lab_id: UUID) -> list[Section]:
    """The sections this lab runs (staff can only be assigned to these)."""
    return await repository.get_sections(session, lab_id)


async def lab_slug(session: AsyncSession, lab_id: UUID) -> str:
    """The signed-in lab's address, for links (inside a lab transaction)."""
    lab = await repository.get_lab(session, lab_id)
    if lab is None:
        raise lab_not_found()
    return lab.slug


async def lab_timezone(session: AsyncSession, lab_id: UUID) -> ZoneInfo:
    """The lab's own timezone: "today" for ages and dates is the lab's today."""
    lab = await repository.get_lab(session, lab_id)
    if lab is None:
        raise lab_not_found()
    return ZoneInfo(lab.timezone)


@dataclass(frozen=True)
class Letterhead:
    """What a lab's reports carry at the top (decision 041)."""

    name: str
    legal_name: str | None
    address: str | None
    phone: str | None
    email: str | None
    logo_key: str | None
    timezone: ZoneInfo
    active: bool
    link_expiry_hours: int
    signatories: tuple[tuple[str, str], ...] = ()


# FLOWS §7 (Uzoma, 6 Dec 2026): result links last 48 hours unless the lab says otherwise.
DEFAULT_LINK_EXPIRY_HOURS = 48


async def letterhead(session: AsyncSession, lab_id: UUID) -> Letterhead:
    lab = await repository.get_lab(session, lab_id)
    if lab is None:
        raise lab_not_found()
    return Letterhead(
        name=lab.name,
        legal_name=lab.legal_name,
        address=lab.address,
        phone=lab.phone,
        email=lab.email,
        logo_key=lab.logo_key,
        timezone=ZoneInfo(lab.timezone),
        active=lab.status is LabStatus.ACTIVE,
        link_expiry_hours=_link_hours(lab.settings),
        signatories=tuple((s["name"], s["title"]) for s in _signatories(lab.settings or {})),
    )


def _link_hours(settings: dict[str, Any]) -> int:
    hours = settings.get("link_expiry_hours", DEFAULT_LINK_EXPIRY_HOURS)
    if not isinstance(hours, int) or isinstance(hours, bool):
        return DEFAULT_LINK_EXPIRY_HOURS
    return min(max(hours, 1), 7 * 24)  # an hour to a week, whatever is stored


# FLOWS §6: 15 minutes per level unless the lab sets otherwise.
DEFAULT_ESCALATION_MINUTES = 15


async def escalation_minutes(session: AsyncSession, lab_id: UUID) -> int:
    lab = await repository.get_lab(session, lab_id)
    return _escalation(lab.settings if lab else {})


# ── The Manager's own lab settings (PAGES 32, decision 046) ──────────────
log = logging.getLogger(__name__)


async def _store_picture(key: str, data: bytes, kind: str) -> None:
    """Save a rebuilt picture. If storage can't be reached, a plain message instead of
    the generic error; the failure is logged (and so reaches Sentry), without the file."""
    try:
        await storage.put(key, data, "image/png" if kind == "png" else "image/jpeg")
    except storage.StorageError:
        log.exception("A picture couldn't be saved to file storage.")
        raise AppError(
            503,
            "upload_unavailable",
            "The picture couldn't be saved right now. Try again in a moment.",
        ) from None


MAX_LOGO_BYTES = 1024 * 1024  # 1 MB: rebuilt and shrunk to 1,024 px anyway (068)
LOGO_MAX_SIDE = 1024  # pixels: sharp on a report and a sign-in page, still small
_CONTACT_FIELDS = ("legal_name", "address", "phone", "email")


def _manager(claims: AccessClaims) -> None:
    if "manager" not in claims.roles:
        raise AppError(403, "forbidden", "Only the Manager changes the lab's settings.")


def _settings_out(lab: Lab) -> LabSettingsOut:
    settings = lab.settings or {}
    return LabSettingsOut(
        name=lab.name,
        slug=lab.slug,
        timezone=lab.timezone,
        legal_name=lab.legal_name,
        address=lab.address,
        phone=lab.phone,
        email=lab.email,
        has_logo=lab.logo_key is not None,
        logo_version=logo_version(lab.logo_key),
        signatories=[Signatory(**s) for s in _signatories(settings)],
        link_expiry_hours=_link_hours(settings),
        escalation_minutes=_escalation(settings),
    )


def logo_version(key: str | None) -> str | None:
    # The key ends in a fresh id each upload, so its last part changes with the logo.
    return key.rsplit("/", 1)[-1].split(".", 1)[0] if key else None


def _signatories(settings: dict[str, Any]) -> list[dict[str, str]]:
    found = settings.get("signatories")
    if not isinstance(found, list):
        return []
    return [
        {"name": str(s["name"]), "title": str(s["title"])}
        for s in found
        if isinstance(s, dict) and s.get("name") and s.get("title")
    ][:3]


def _escalation(settings: dict[str, Any]) -> int:
    minutes = settings.get("escalation_minutes", DEFAULT_ESCALATION_MINUTES)
    if not isinstance(minutes, int) or isinstance(minutes, bool):
        return DEFAULT_ESCALATION_MINUTES
    return min(max(minutes, 5), 120)


async def lab_settings(claims: AccessClaims) -> LabSettingsOut:
    _manager(claims)
    async with lab_transaction(claims.lab_id) as session:
        lab = await repository.get_lab(session, claims.lab_id)
        if lab is None:
            raise lab_not_found()
        return _settings_out(lab)


async def update_lab_settings(
    claims: AccessClaims, body: LabSettingsUpdate, key: str | None, client: "ClientInfo"
) -> LabSettingsOut | dict[str, Any]:
    """Contact details, signatories and timings. Each change is audited with what it
    replaced; the platform-owned name, address and timezone can't be changed here."""
    _manager(claims)
    sent = body.model_dump(exclude_unset=True)

    async def action() -> LabSettingsOut:
        lab = await repository.get_lab(session, claims.lab_id, lock=True)
        if lab is None:
            raise lab_not_found()
        before: dict[str, Any] = {}
        after: dict[str, Any] = {}
        for field in _CONTACT_FIELDS:
            if field in sent:
                value = (sent[field] or "").strip() or None
                if getattr(lab, field) != value:
                    before[field], after[field] = getattr(lab, field), value
                    setattr(lab, field, value)
        settings = dict(lab.settings or {})
        for field in ("signatories", "link_expiry_hours", "escalation_minutes"):
            if field in sent and sent[field] is not None and settings.get(field) != sent[field]:
                before[field], after[field] = settings.get(field), sent[field]
                settings[field] = sent[field]
        if after:
            lab.settings = settings
            lab.updated_at = datetime.now(UTC)
            await session.flush()
            await audit.record(
                session,
                lab_id=claims.lab_id,
                actor_type=ActorType.USER,
                actor_id=claims.user_id,
                action="lab.settings_updated",
                entity="lab",
                entity_id=claims.lab_id,
                before=before,
                after=after,
                ip=client.ip,
            )
        return _settings_out(lab)

    fingerprint = request_hash(["lab-settings", body.model_dump(mode="json", exclude_unset=True)])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)


async def set_logo(claims: AccessClaims, data: bytes, client: "ClientInfo") -> LabSettingsOut:
    _manager(claims)
    if not data:
        raise AppError(422, "logo_empty", "Choose a logo file.", "logo")
    if len(data) > MAX_LOGO_BYTES:
        raise AppError(422, "logo_too_large", "The logo must be 1 MB or smaller.", "logo")
    # Rebuilt from its pixels, off the event loop (decision 068): only that is stored.
    data, kind = await asyncio.to_thread(images.rebuild, data, "logo", LOGO_MAX_SIDE)
    key = f"labs/{claims.lab_id}/logo/{uuid7()}.{kind}"
    await _store_picture(key, data, kind)
    async with lab_transaction(claims.lab_id) as session:
        lab = await repository.get_lab(session, claims.lab_id, lock=True)
        if lab is None:
            raise lab_not_found()
        previous, lab.logo_key = lab.logo_key, key
        lab.updated_at = datetime.now(UTC)
        await session.flush()
        await audit.record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="lab.logo_changed",
            entity="lab",
            entity_id=claims.lab_id,
            before={"logo_key": previous},
            after={"logo_key": key, "bytes": len(data)},
            ip=client.ip,
        )
        return _settings_out(lab)


async def remove_logo(claims: AccessClaims, client: "ClientInfo") -> LabSettingsOut:
    """Stops using the logo. The file itself is kept: earlier reports were made with it."""
    _manager(claims)
    async with lab_transaction(claims.lab_id) as session:
        lab = await repository.get_lab(session, claims.lab_id, lock=True)
        if lab is None:
            raise lab_not_found()
        if lab.logo_key is not None:
            previous, lab.logo_key = lab.logo_key, None
            lab.updated_at = datetime.now(UTC)
            await session.flush()
            await audit.record(
                session,
                lab_id=claims.lab_id,
                actor_type=ActorType.USER,
                actor_id=claims.user_id,
                action="lab.logo_removed",
                entity="lab",
                entity_id=claims.lab_id,
                before={"logo_key": previous},
                ip=client.ip,
            )
        return _settings_out(lab)


async def public_logo(slug: str) -> tuple[bytes, str]:
    """A lab's logo for its sign-in page and patient pages: public branding."""
    async with transaction() as session:
        lab = await find_public_lab(session, slug)
    if not lab.logo_key:
        raise AppError(404, "no_logo", "This lab has no logo.")
    try:
        data = await storage.get(lab.logo_key)
    except storage.StorageError as error:
        raise AppError(404, "no_logo", "This lab's logo isn't available.") from error
    return data, "image/png" if lab.logo_key.endswith(".png") else "image/jpeg"


# ── The lab's public landing page (decision 055) ─────────────────────────
# 4 MB: under every request limit on the web host's proxy (decision 071).
MAX_BACKGROUND_BYTES = 4 * 1024 * 1024
BACKGROUND_MAX_SIDE = 2560  # pixels: full-screen on a large monitor
_LANDING_TEXT = ("template", "statement", "about", "mission", "vision")


def _landing(settings: dict[str, Any]) -> dict[str, Any]:
    """The stored landing content, with defaults: every lab has a page from the day it
    joins, even before the Manager writes anything."""
    raw = settings.get("landing")
    stored: dict[str, Any] = raw if isinstance(raw, dict) else {}
    content = LandingContent.model_validate(
        {k: stored.get(k) for k in _LANDING_TEXT if stored.get(k) is not None}
    )
    return content.model_dump() | {"background_key": stored.get("background_key")}


def _landing_out(lab: Lab) -> LandingOut:
    landing = _landing(lab.settings or {})
    return LandingOut(
        slug=lab.slug,
        background_version=logo_version(landing.pop("background_key")),
        **landing,
    )


async def lab_landing(claims: AccessClaims) -> LandingOut:
    _manager(claims)
    async with lab_transaction(claims.lab_id) as session:
        lab = await repository.get_lab(session, claims.lab_id)
        if lab is None:
            raise lab_not_found()
        return _landing_out(lab)


async def update_landing(
    claims: AccessClaims, body: LandingContent, key: str | None, client: "ClientInfo"
) -> LandingOut | dict[str, Any]:
    """The template and the words. Blank text clears a part; it then isn't shown."""
    _manager(claims)
    new = {k: (v.strip() or None) if isinstance(v, str) else v for k, v in body}

    async def action() -> LandingOut:
        lab = await repository.get_lab(session, claims.lab_id, lock=True)
        if lab is None:
            raise lab_not_found()
        settings = dict(lab.settings or {})
        current = _landing(settings)
        before = {k: current[k] for k in _LANDING_TEXT if current[k] != new[k]}
        after = {k: new[k] for k in before}
        if after:
            settings["landing"] = dict(settings.get("landing") or {}) | after
            lab.settings = settings
            lab.updated_at = datetime.now(UTC)
            await session.flush()
            await audit.record(
                session,
                lab_id=claims.lab_id,
                actor_type=ActorType.USER,
                actor_id=claims.user_id,
                action="lab.landing_updated",
                entity="lab",
                entity_id=claims.lab_id,
                before=before,
                after=after,
                ip=client.ip,
            )
        return _landing_out(lab)

    fingerprint = request_hash(["lab-landing", body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)


async def set_background(claims: AccessClaims, data: bytes, client: "ClientInfo") -> LandingOut:
    """The landing page's background picture: PNG or JPEG, 4 MB at most."""
    _manager(claims)
    if not data:
        raise AppError(422, "background_empty", "Choose a picture.", "background")
    if len(data) > MAX_BACKGROUND_BYTES:
        raise AppError(
            422, "background_too_large", "The picture must be 4 MB or smaller.", "background"
        )
    data, kind = await asyncio.to_thread(images.rebuild, data, "background", BACKGROUND_MAX_SIDE)
    key = f"labs/{claims.lab_id}/background/{uuid7()}.{kind}"
    await _store_picture(key, data, kind)
    return await _set_background_key(claims, key, client, size=len(data))


async def remove_background(claims: AccessClaims, client: "ClientInfo") -> LandingOut:
    """Stops showing the picture; the page falls back to the lab's colours."""
    _manager(claims)
    return await _set_background_key(claims, None, client)


async def _set_background_key(
    claims: AccessClaims, key: str | None, client: "ClientInfo", size: int | None = None
) -> LandingOut:
    async with lab_transaction(claims.lab_id) as session:
        lab = await repository.get_lab(session, claims.lab_id, lock=True)
        if lab is None:
            raise lab_not_found()
        settings = dict(lab.settings or {})
        landing = dict(settings.get("landing") or {})
        previous = landing.get("background_key")
        if previous != key:
            landing["background_key"] = key
            settings["landing"] = landing
            lab.settings = settings
            lab.updated_at = datetime.now(UTC)
            await session.flush()
            await audit.record(
                session,
                lab_id=claims.lab_id,
                actor_type=ActorType.USER,
                actor_id=claims.user_id,
                action="lab.background_changed" if key else "lab.background_removed",
                entity="lab",
                entity_id=claims.lab_id,
                before={"background_key": previous},
                after={"background_key": key, "bytes": size} if key else None,
                ip=client.ip,
            )
        return _landing_out(lab)


async def public_landing(slug: str) -> PublicLanding:
    """The lab's public page. A suspended or closed lab still has a page: it says so,
    and offers no sign-in (the page decides from `status`)."""
    if not _SLUG.match(slug):
        raise lab_not_found()
    async with transaction() as session:
        row = await repository.get_public_landing(session, slug)
    if row is None:
        raise lab_not_found()
    landing = _landing({"landing": row.landing})
    return PublicLanding(
        name=row.name,
        slug=row.slug,
        status=row.status,
        logo_version=logo_version(row.logo_key),
        background_version=logo_version(landing.pop("background_key")),
        address=row.address,
        phone=row.phone,
        email=row.email,
        **landing,
    )


async def public_background(slug: str) -> tuple[bytes, str]:
    if not _SLUG.match(slug):
        raise lab_not_found()
    async with transaction() as session:
        row = await repository.get_public_landing(session, slug)
    key = _landing({"landing": row.landing})["background_key"] if row else None
    if not key:
        raise AppError(404, "no_background", "This lab has no background picture.")
    try:
        data = await storage.get(key)
    except storage.StorageError as error:
        raise AppError(404, "no_background", "This lab's picture isn't available.") from error
    return data, "image/png" if key.endswith(".png") else "image/jpeg"
