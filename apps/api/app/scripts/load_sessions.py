"""Staff and live sessions for the k6 load tests (TESTING.md §9, decision 065).

    uv run python -m app.scripts.perf_seed                       # first: the dataset
    uv run python -m app.scripts.load_sessions sessions.json     # then: 200 staff

For every perf lab: 6 Lab Scientists, 2 Chief Scientists and 2 Front Desk staff (200
across 20 labs, as TESTING.md asks), each with a signed-in session. The file lists
their refresh tokens; k6 swaps each for an access token through the real /refresh, so
Chief Scientists need no authenticator codes (two-step sign-in has its own tests).
Also one Lab Scientist per lab who signs in with a password only, for the login storm.

The tokens are as powerful as a real sign-in, so: test databases only (it refuses
staging and production), and the file lives only on the throwaway CI machine.
"""

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import Connection, create_engine, text

from app.core.config import get_settings
from app.core.ids import uuid7
from app.core.security import hash_password, new_refresh_token
from app.scripts.perf_seed import PASSWORD

STAFF = (("bench", "lab_scientist", 6), ("chief", "chief_scientist", 2), ("desk", "front_desk", 2))


def _staff(
    db: Connection, lab: str, slug: str, kind: str, role: str, n: int, copies: int
) -> list[str]:
    """One staff member signed in on `copies` devices; returns their refresh tokens.
    Each k6 virtual user needs its own session: a refresh token rotates on every use,
    and two users sharing one would look like a stolen token (the family is revoked)."""
    user = uuid7()
    db.execute(
        text(
            "INSERT INTO users (id, lab_id, full_name, email, status) "
            "VALUES (:id, :lab, :name, :email, 'active')"
        ),
        {"id": user, "lab": lab, "name": f"Load {kind} {n}", "email": f"{kind}{n}@{slug}.example"},
    )
    db.execute(
        text(
            "INSERT INTO user_roles (lab_id, user_id, role) VALUES (:l, :u, CAST(:r AS staff_role))"
        ),
        {"l": lab, "u": user, "r": role},
    )
    if role != "front_desk":
        db.execute(
            text(
                "INSERT INTO user_sections (lab_id, user_id, section) VALUES (:l, :u, 'chem_path')"
            ),
            {"l": lab, "u": user},
        )
    tokens = []
    for _ in range(copies):
        token, token_hash = new_refresh_token()
        session = uuid7()
        db.execute(
            text(
                "INSERT INTO sessions (id, lab_id, user_id, family_id, refresh_token_hash, "
                "expires_at) VALUES (:id, :lab, :user, :id, :hash, :exp)"
            ),
            {
                "id": session,
                "lab": lab,
                "user": user,
                "hash": token_hash,
                "exp": datetime.now(UTC) + timedelta(days=1),
            },
        )
        tokens.append(token)
    return tokens


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("out", type=Path, help="where to write the sessions (JSON)")
    parser.add_argument(
        "--copies", type=int, default=1, help="sessions per staff member (one per k6 user)"
    )
    args = parser.parse_args()

    settings = get_settings()
    if settings.environment in ("staging", "production"):
        sys.exit("Load sessions are for test databases only.")
    if settings.migration_database_url is None:
        sys.exit("Set MIGRATION_DATABASE_URL first.")

    sessions: list[dict[str, str]] = []
    storm: list[dict[str, str]] = []
    engine = create_engine(settings.migration_database_url)
    with engine.begin() as db:
        labs = db.execute(
            text("SELECT id, slug FROM labs WHERE slug LIKE 'perf-%' ORDER BY slug")
        ).all()
        if not labs:
            sys.exit("No perf labs: run `python -m app.scripts.perf_seed` first.")
        password_hash = hash_password(PASSWORD)
        for lab in labs:
            for kind, role, count in STAFF:
                for n in range(1, count + 1):
                    for token in _staff(db, lab.id, lab.slug, kind, role, n, args.copies):
                        sessions.append({"lab": lab.slug, "kind": kind, "token": token})
            # The login storm's account: a password, no two-step sign-in.
            email = f"storm@{lab.slug}.example"
            storm_user = uuid7()
            db.execute(
                text(
                    "INSERT INTO users (id, lab_id, full_name, email, password_hash, status) "
                    "VALUES (:id, :lab, 'Load storm', :email, :hash, 'active')"
                ),
                {"id": storm_user, "lab": lab.id, "email": email, "hash": password_hash},
            )
            db.execute(
                text(
                    "INSERT INTO user_roles (lab_id, user_id, role) "
                    "VALUES (:l, :u, 'lab_scientist')"
                ),
                {"l": lab.id, "u": storm_user},
            )
            storm.append({"lab": lab.slug, "email": email})
    engine.dispose()

    args.out.write_text(
        json.dumps({"sessions": sessions, "storm": storm, "password": PASSWORD}),
        encoding="utf-8",
    )
    print(f"{len(sessions)} sessions across {len(labs)} labs written to {args.out}")


if __name__ == "__main__":
    main()
