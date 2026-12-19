"""Test factories: plain SQL as the OWNER role, so each test states exactly what exists.

Only tests import this module. Fictional people and labs only (CLAUDE.md §4).
"""

from uuid import UUID

from sqlalchemy import Connection, text

from app.core.ids import uuid7
from app.core.security import hash_password

PASSWORD = "correct horse battery staple"  # noqa: S105  # test-only
PASSWORD_HASH = hash_password(PASSWORD)  # hashed once: Argon2 is slow on purpose


def make_lab(db: Connection, slug: str = "demo", status: str = "active") -> UUID:
    lab_id = uuid7()
    db.execute(
        text("INSERT INTO labs (id, name, slug, status) VALUES (:id, :name, :slug, :status)"),
        {"id": lab_id, "name": f"{slug.title()} Laboratory", "slug": slug, "status": status},
    )
    return lab_id


def make_user(
    db: Connection,
    lab_id: UUID,
    email: str = "ada@demo-lab.example",
    *,
    roles: tuple[str, ...] = ("lab_scientist",),
    sections: tuple[str, ...] = ("chem_path",),
    status: str = "active",
    password_hash: str | None = PASSWORD_HASH,
    totp_secret: str | None = None,
    totp_required: bool = False,
) -> UUID:
    """A staff member. With `totp_secret`, two-step sign-in is already on (encrypted)."""
    from app.core.platform_security import encrypt_secret

    user_id = uuid7()
    db.execute(
        text(
            "INSERT INTO users (id, lab_id, full_name, email, password_hash, status, "
            "totp_secret_enc, totp_required) "
            "VALUES (:id, :lab, 'Ada Nwosu', :email, :hash, :status, :secret, :required)"
        ),
        {
            "id": user_id,
            "lab": lab_id,
            "email": email,
            "hash": password_hash,
            "status": status,
            "secret": encrypt_secret(totp_secret) if totp_secret else None,
            "required": totp_required,
        },
    )
    for role in roles:
        db.execute(
            text("INSERT INTO user_roles VALUES (:lab, :user, :role)"),
            {"lab": lab_id, "user": user_id, "role": role},
        )
    for section in sections:
        db.execute(
            text("INSERT INTO user_sections VALUES (:lab, :user, :section)"),
            {"lab": lab_id, "user": user_id, "section": section},
        )
    return user_id


ADMIN_EMAIL = "admin@platform.example"


def make_admin(
    db: Connection,
    *,
    totp_secret: str | None = None,
    active: bool = True,
    email: str = ADMIN_EMAIL,
    full_name: str = "Platform Admin",
) -> UUID:
    """A super-admin. With `totp_secret`, 2FA is already set up (stored encrypted)."""
    from app.core.platform_security import encrypt_secret

    admin_id = uuid7()
    db.execute(
        text(
            "INSERT INTO platform_admins (id, email, full_name, password_hash, totp_secret_enc, "
            "active) VALUES (:id, :email, :name, :hash, :secret, :active)"
        ),
        {
            "id": admin_id,
            "email": email,
            "name": full_name,
            "hash": PASSWORD_HASH,
            "secret": encrypt_secret(totp_secret) if totp_secret else None,
            "active": active,
        },
    )
    return admin_id


def session_headers(
    db: Connection,
    lab_id: UUID,
    user_id: UUID,
    roles: tuple[str, ...],
    sections: tuple[str, ...] = (),
) -> dict[str, str]:
    """A live session for `user_id` and the Authorization header for it, skipping
    sign-in and 2FA. For tests of signed-in routes."""
    from datetime import UTC, datetime, timedelta

    from app.core.security import AccessClaims, create_access_token

    session_id = uuid7()
    db.execute(
        text(
            "INSERT INTO sessions (id, lab_id, user_id, family_id, refresh_token_hash, expires_at) "
            "VALUES (:id, :lab, :user, :id, :hash, :exp)"
        ),
        {
            "id": session_id,
            "lab": lab_id,
            "user": user_id,
            "hash": f"test-{session_id}",
            "exp": datetime.now(UTC) + timedelta(days=1),
        },
    )
    claims = AccessClaims(
        user_id=user_id, lab_id=lab_id, session_id=session_id, roles=roles, sections=sections
    )
    return {"Authorization": f"Bearer {create_access_token(claims)}"}


def enable_sections(db: Connection, lab_id: UUID, *sections: str) -> None:
    for section in sections:
        db.execute(
            text("INSERT INTO lab_sections (lab_id, section) VALUES (:l, :s)"),
            {"l": lab_id, "s": section},
        )


def real_png(width: int = 8, height: int = 8) -> bytes:
    """A genuine PNG (uploads are decoded and rebuilt, decision 068)."""
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (width, height), (40, 90, 160)).save(out, "PNG")
    return out.getvalue()


def png_size(data: bytes) -> tuple[int, int]:
    """The width and height of PNG bytes; fails if they aren't a readable PNG."""
    import io

    from PIL import Image

    with Image.open(io.BytesIO(data), formats=["PNG"]) as picture:
        picture.load()
        return picture.size
