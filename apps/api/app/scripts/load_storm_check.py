"""After the login storm: no partial sessions (TESTING.md §9, decision 065).

    uv run python -m app.scripts.load_storm_check counts.json

k6 counts the sign-ins it saw succeed. Every one must have left exactly one session
in the database, and nothing else may have: no session from a sign-in that failed
halfway, none lost from one that succeeded. Exit code 1 when they differ.
"""

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

from app.core.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("counts", type=Path, help="the counts k6 wrote (COUNTS=...)")
    args = parser.parse_args()
    expected = int(json.loads(args.counts.read_text(encoding="utf-8"))["signed_in"])

    settings = get_settings()
    if settings.migration_database_url is None:
        sys.exit("Set MIGRATION_DATABASE_URL first.")
    engine = create_engine(settings.migration_database_url)
    with engine.connect() as db:
        found = db.execute(
            text(
                "SELECT count(*) FROM sessions s JOIN users u ON u.id = s.user_id "
                "WHERE u.email LIKE 'storm@perf-%'"
            )
        ).scalar_one()
    engine.dispose()

    print(f"Sign-ins k6 saw succeed: {expected:,}. Sessions in the database: {found:,}.")
    if found != expected:
        sys.exit("Mismatch: a sign-in left a partial session, or lost one.")
    print("Every successful sign-in left exactly one session, and nothing else did.")


if __name__ == "__main__":
    main()
