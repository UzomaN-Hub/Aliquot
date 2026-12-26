"""Reset staging to a clean showcase (decision 076).

    uv run python -m app.scripts.staging_reset --confirm RESET

Deletes EVERY lab, user, patient, request, result, report, audit entry and job on the
staging database, then rebuilds the empty structure from the migrations. The
platform's super-admins are kept exactly as they are (their passwords, authenticator
secrets and recovery codes), so the console signs in as before. Afterwards the
"Demo lab on staging" workflow adds the one fictional showcase lab.

Run by the "Reset staging to a showcase" workflow (it types the confirmation) or on
your own computer with the staging owner URL. It refuses anything but staging, and
does nothing without --confirm RESET. Stored files (report PDFs, logos) live in the
storage bucket and are emptied there separately.
"""

import argparse
import sys
from typing import Any

from app.scripts.demo_seed import _configure

# The console's accounts: kept across the reset. Order matters (codes need admins).
KEEP = ("platform_admins", "platform_recovery_codes")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--confirm", required=True, help="type RESET to delete everything")
    args = parser.parse_args()
    if args.confirm != "RESET":
        sys.exit("Nothing done: pass --confirm RESET to delete all staging data.")

    _configure(staging=True)  # staging settings; asks for the owner URL if not set

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import MetaData, Table, create_engine, func, select

    from app.core.config import get_settings

    settings = get_settings()
    if settings.environment != "staging" or settings.migration_database_url is None:
        sys.exit("Refusing: this only resets staging.")
    engine = create_engine(settings.migration_database_url)

    # 1. Keep the console's accounts.
    kept: dict[str, list[dict[str, Any]]] = {}
    with engine.connect() as db:
        for name in KEEP:
            table = Table(name, MetaData(), autoload_with=db)
            kept[name] = [dict(row._mapping) for row in db.execute(select(table))]
    print(f"Keeping {len(kept['platform_admins'])} super-admin(s).")

    # 2. Rebuild the empty structure: every table, function and policy, from zero.
    config = Config("alembic.ini")
    command.downgrade(config, "base")
    command.upgrade(config, "head")

    # 3. Put the accounts back, unchanged.
    with engine.begin() as db:
        for name in KEEP:
            if kept[name]:
                db.execute(Table(name, MetaData(), autoload_with=db).insert(), kept[name])
        labs = Table("labs", MetaData(), autoload_with=db)
        remaining = db.execute(select(func.count()).select_from(labs)).scalar_one()
    engine.dispose()
    print(f"Staging is empty ({remaining} labs) with the console's accounts restored.")


if __name__ == "__main__":
    main()
