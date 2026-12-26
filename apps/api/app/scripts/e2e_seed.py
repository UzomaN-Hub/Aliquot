"""Database for the browser (end-to-end) tests: `uv run python -m app.scripts.e2e_seed`.

Same as dev_db (migrate, role passwords, Tavnit Labs) plus, per browser:
- a console admin with no 2FA, so Chromium, Firefox and WebKit each run the full 2FA
  setup without tripping over each other (re-running resets it);
- a "team" admin whose 2FA secret is known to the tests (e2e/console-team.spec.ts),
  so the team test can sign in directly;
- an "account" admin, also with a known secret, for My account (e2e/console-account.spec.ts).
  Re-running signs out its old sessions and cancels its unused recovery codes, since the
  test changes its password, codes and phone;
- two Tavnit Labs Managers with 2FA on and a known secret, one each for
  e2e/lab-staff.spec.ts and e2e/lab-catalogue.spec.ts (sharing one would reuse codes);
- a Tavnit Labs Chemical Pathology Chief Scientist with 2FA on and the same known
  secret, who verifies results in e2e/lab-request.spec.ts;
- a Tavnit Labs Manager with no 2FA (e2e/lab-two-step.spec.ts), so each browser sets up
  two-step sign-in, saves recovery codes and signs in with one. Re-running turns it off
  again, signs out its sessions and cancels its codes.
Fictional data; refuses to run outside ENVIRONMENT=local.
"""

from sqlalchemy import Connection, create_engine, text

from app.core.config import get_settings
from app.core.ids import uuid7
from app.core.platform_security import encrypt_secret
from app.core.security import hash_password
from app.scripts.dev_db import (
    LAB_SLUG,
    STAFF_PASSWORD,
    migrate,
    seed_working_lab,
    set_app_role_password,
)

BROWSERS = ("chromium", "firefox", "webkit")
E2E_ADMIN_PASSWORD = "e2e-admin-password-2026"  # noqa: S105  # fictional, test-only
# A test-only authenticator secret (base32), the same in e2e/console-team.spec.ts.
E2E_TEAM_TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"  # noqa: S105  # fictional, test-only
# The same in e2e/lab-staff.spec.ts: a Tavnit Manager who signs in straight to Staff.
E2E_STAFF_TOTP_SECRET = "MFRGGZDFMZTWQ2LKNNWG23TPOBYXE43U"  # noqa: S105  # fictional, test-only
# The same in e2e/console-account.spec.ts.
E2E_ACCOUNT_TOTP_SECRET = "KRUGS4ZANFZSAYJAORSXG5BAONSWG4TF"  # noqa: S105  # fictional, test-only


def main() -> None:
    settings = get_settings()
    if settings.environment != "local":
        raise SystemExit("e2e_seed only runs with ENVIRONMENT=local.")
    if settings.migration_database_url is None:
        raise SystemExit("Set MIGRATION_DATABASE_URL first.")

    migrate()
    engine = create_engine(settings.migration_database_url)
    password_hash = hash_password(E2E_ADMIN_PASSWORD)
    staff_hash = hash_password(STAFF_PASSWORD)
    with engine.begin() as connection:
        set_app_role_password(connection, settings.database_url)
        set_app_role_password(connection, settings.platform_database_url)
        seed_working_lab(connection)
        for browser in BROWSERS:
            connection.execute(
                text(
                    "INSERT INTO platform_admins (id, email, full_name, password_hash) "
                    "VALUES (:id, :email, :name, :hash) "
                    "ON CONFLICT (email) DO UPDATE SET password_hash = EXCLUDED.password_hash, "
                    "totp_secret_enc = NULL, totp_last_step = NULL, totp_failed_attempts = 0, "
                    "totp_locked_until = NULL, active = true"
                ),
                {
                    "id": uuid7(),
                    "email": f"e2e-{browser}@platform.example",
                    "name": f"E2E Admin {browser.title()}",
                    "hash": password_hash,
                },
            )
            connection.execute(
                text(
                    "INSERT INTO platform_admins (id, email, full_name, password_hash, "
                    "totp_secret_enc) VALUES (:id, :email, :name, :hash, :secret) "
                    "ON CONFLICT (email) DO UPDATE SET password_hash = EXCLUDED.password_hash, "
                    "totp_secret_enc = EXCLUDED.totp_secret_enc, totp_last_step = NULL, "
                    "totp_failed_attempts = 0, totp_locked_until = NULL, active = true, "
                    "deactivated_at = NULL"
                ),
                {
                    "id": uuid7(),
                    "email": f"e2e-team-{browser}@platform.example",
                    "name": f"E2E Team {browser.title()}",
                    "hash": password_hash,
                    "secret": encrypt_secret(E2E_TEAM_TOTP_SECRET),
                },
            )
            _seed_account_admin(connection, browser, password_hash)
            _seed_lab_manager(connection, browser, staff_hash)
            # One Manager per spec: two specs signing in as the same person within one
            # 30-second step would reuse a 2FA code, which the app rightly refuses.
            for prefix in (
                "e2e-staff-manager",
                "e2e-catalogue-manager",
                "e2e-request-manager",
                "e2e-haem-manager",
                "e2e-micro-manager",
                "e2e-statement-manager",
                "e2e-forms-manager",
                "e2e-manual-manager",
            ):
                _seed_lab_manager(
                    connection,
                    browser,
                    staff_hash,
                    prefix=prefix,
                    totp_secret=E2E_STAFF_TOTP_SECRET,
                )
            # A Chemical Pathology Chief Scientist who verifies (e2e/lab-request.spec.ts).
            _seed_lab_manager(
                connection,
                browser,
                staff_hash,
                prefix="e2e-chief",
                totp_secret=E2E_STAFF_TOTP_SECRET,
                role="chief_scientist",
                section="chem_path",
            )
            # A Microbiology Chief Scientist who releases the report (e2e/lab-micro.spec.ts).
            _seed_lab_manager(
                connection,
                browser,
                staff_hash,
                prefix="e2e-micro-chief",
                totp_secret=E2E_STAFF_TOTP_SECRET,
                role="chief_scientist",
                section="microbiology",
            )
            # A Microbiology Lab Scientist for the workbench (e2e/lab-micro.spec.ts).
            _seed_lab_manager(
                connection,
                browser,
                staff_hash,
                prefix="e2e-micro",
                role="lab_scientist",
                section="microbiology",
            )
    engine.dispose()
    print("E2E database ready: Tavnit Labs + three console admins and a Manager per browser.")


def _seed_account_admin(connection: Connection, browser: str, password_hash: str) -> None:
    """Back to a known start: the seed password and secret, no live sessions or codes.
    Nothing is deleted (sessions and codes are revoked, as the app itself does)."""
    params = {"email": f"e2e-account-{browser}@platform.example"}
    connection.execute(
        text(
            "INSERT INTO platform_admins (id, email, full_name, password_hash, "
            "totp_secret_enc) VALUES (:id, :email, :name, :hash, :secret) "
            "ON CONFLICT (email) DO UPDATE SET password_hash = EXCLUDED.password_hash, "
            "totp_secret_enc = EXCLUDED.totp_secret_enc, totp_last_step = NULL, "
            "totp_failed_attempts = 0, totp_locked_until = NULL, active = true, "
            "deactivated_at = NULL, password_changed_at = NULL"
        ),
        params
        | {
            "id": uuid7(),
            "name": f"E2E Account {browser.title()}",
            "hash": password_hash,
            "secret": encrypt_secret(E2E_ACCOUNT_TOTP_SECRET),
        },
    )
    connection.execute(
        text(
            "UPDATE platform_sessions SET revoked_at = now() WHERE revoked_at IS NULL "
            "AND admin_id = (SELECT id FROM platform_admins WHERE email = :email)"
        ),
        params,
    )
    connection.execute(
        text(
            "UPDATE platform_recovery_codes SET revoked_at = now() WHERE used_at IS NULL "
            "AND revoked_at IS NULL "
            "AND admin_id = (SELECT id FROM platform_admins WHERE email = :email)"
        ),
        params,
    )


def _seed_lab_manager(
    connection: Connection,
    browser: str,
    password_hash: str,
    *,
    prefix: str = "e2e-manager",
    totp_secret: str | None = None,
    role: str = "manager",
    section: str | None = None,
) -> None:
    """A Tavnit Manager back at the start: password set, two-step sign-in off (or on with
    a secret the tests know), no live sessions or recovery codes. Runs as the owner, so
    RLS doesn't apply here."""
    params = {"email": f"{prefix}-{browser}@tavnit-labs.example", "slug": LAB_SLUG}
    connection.execute(
        text(
            "INSERT INTO users (id, lab_id, full_name, email, password_hash, status, "
            "totp_secret_enc) "
            "SELECT :id, id, :name, :email, :hash, 'active', :secret FROM labs WHERE slug = :slug "
            "ON CONFLICT (lab_id, email) DO UPDATE SET password_hash = EXCLUDED.password_hash, "
            "status = 'active', totp_secret_enc = EXCLUDED.totp_secret_enc, "
            "totp_last_step = NULL, totp_failed_attempts = 0, totp_locked_until = NULL"
        ),
        params
        | {
            "id": uuid7(),
            "name": f"E2E {prefix.removeprefix('e2e-').replace('-', ' ').title()} "
            f"{browser.title()}",
            "hash": password_hash,
            "secret": encrypt_secret(totp_secret) if totp_secret else None,
        },
    )
    connection.execute(
        text(
            "INSERT INTO user_roles (lab_id, user_id, role) "
            "SELECT lab_id, id, CAST(:role AS staff_role) FROM users WHERE email = :email "
            "AND lab_id = (SELECT id FROM labs WHERE slug = :slug) ON CONFLICT DO NOTHING"
        ),
        params | {"role": role},
    )
    if section is not None:
        connection.execute(
            text(
                "INSERT INTO user_sections (lab_id, user_id, section) "
                "SELECT lab_id, id, CAST(:section AS lab_section) FROM users WHERE email = :email "
                "AND lab_id = (SELECT id FROM labs WHERE slug = :slug) ON CONFLICT DO NOTHING"
            ),
            params | {"section": section},
        )
    for table, still_live in (
        ("sessions", "revoked_at IS NULL"),
        ("recovery_codes", "used_at IS NULL AND revoked_at IS NULL"),
    ):
        connection.execute(
            # Table and condition come from the fixed tuple above, never from input.
            # nosemgrep
            text(
                f"UPDATE {table} SET revoked_at = now() WHERE {still_live} "  # noqa: S608  # fixed names
                "AND user_id = (SELECT u.id FROM users u JOIN labs l ON l.id = u.lab_id "
                "WHERE l.slug = :slug AND u.email = :email)"
            ),
            params,
        )


if __name__ == "__main__":
    main()
