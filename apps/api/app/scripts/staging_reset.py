"""Reset staging to a clean showcase (decision 076).

    uv run python -m app.scripts.staging_reset --confirm RESET

Empties EVERY table on the staging database (labs, users, patients, requests,
results, reports, audit entries, jobs) except the platform's super-admins and their
recovery codes, which stay exactly as they are, so the console signs in as before.
The structure (tables, functions, policies, grants) is left untouched. Afterwards the
"Demo lab on staging" workflow adds the one fictional showcase lab.

All in one transaction: it either empties everything or changes nothing. It refuses
anything but staging and does nothing without --confirm RESET. Stored files (report
PDFs, logos) live in the storage bucket and are emptied there separately.

First version: migrated down to nothing and back up. That fails on a database with
real data (a downgrade re-adds a check that existing rows break), and CI only proves
the down path on an empty database. Emptying the tables needs no downgrade at all.
"""

import argparse
import sys

from app.scripts.demo_seed import _configure

# Kept: the console's accounts, and Alembic's record of the schema version.
KEEP = ("platform_admins", "platform_recovery_codes", "alembic_version")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--confirm", required=True, help="type RESET to delete everything")
    args = parser.parse_args()
    if args.confirm != "RESET":
        sys.exit("Nothing done: pass --confirm RESET to delete all staging data.")

    _configure(staging=True)  # staging settings; asks for the owner URL if not set

    from sqlalchemy import create_engine, text

    from app.core.config import get_settings

    settings = get_settings()
    if settings.environment != "staging" or settings.migration_database_url is None:
        sys.exit("Refusing: this only resets staging.")
    engine = create_engine(settings.migration_database_url)

    with engine.begin() as db:
        admins = db.execute(text("SELECT count(*) FROM platform_admins")).scalar_one()
        tables = [
            name
            for name in db.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            ).scalars()
            if name not in KEEP
        ]
        quote = db.dialect.identifier_preparer.quote
        # Table names come from Postgres's own catalogue and are quoted; nothing from input.
        statement = f"TRUNCATE TABLE {', '.join(quote(t) for t in tables)} RESTART IDENTITY CASCADE"
        db.execute(text(statement))  # nosemgrep
        if db.execute(text("SELECT count(*) FROM platform_admins")).scalar_one() != admins:
            raise RuntimeError("The console's accounts changed: rolled back, nothing done.")
        labs = db.execute(text("SELECT count(*) FROM labs")).scalar_one()
    engine.dispose()
    print(f"Emptied {len(tables)} tables; kept {admins} super-admin(s). Labs left: {labs}.")


if __name__ == "__main__":
    main()
