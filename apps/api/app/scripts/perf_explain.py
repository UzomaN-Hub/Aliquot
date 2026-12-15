"""Query speed on the full dataset (TESTING.md §9, decision 064).

    uv run python -m app.scripts.perf_seed      # first: the million-sample dataset
    uv run python -m app.scripts.perf_explain   # then: every screen's queries

Calls the API the way the screens do, as a staff member of a perf lab (`perf-01`
unless --lab) holding every role. Each SELECT the API runs is explained (`EXPLAIN
ANALYZE`) straight after it runs, on the same connection and inside the same
transaction, so the lab setting and its row security are exactly what the screen had.
Nothing is copied by hand, so this can't drift from the real code.

A query fails when it takes 50 ms or more, or reads a whole large table (a Seq Scan on
a table of more than 100,000 rows: on small tables a Seq Scan is the right choice).
Writes are never explained; only screens that read. The report is printed and, with
--report, saved as Markdown. Exit code 1 when anything fails.

Not covered here: the live-updates stream (load-tested with k6), the console (a few
hundred labs at most), and what runs inside the lookup functions (shown as one step).
"""

import argparse
import asyncio
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event, text

from app.core.config import get_settings

BUDGET_MS = 50.0
LARGE_TABLE_ROWS = 100_000


@dataclass
class Query:
    sql: str
    ms: float
    seq_scans: list[str]
    error: str | None = None


@dataclass
class Screen:
    name: str
    status: int = 0
    queries: list[Query] = field(default_factory=list)

    @property
    def failures(self) -> list[str]:
        found = []
        if self.status >= 400:
            found.append(f"HTTP {self.status}")
        for q in self.queries:
            if q.error:
                found.append(f"could not explain: {q.error}")
            if q.ms >= BUDGET_MS:
                found.append(f"{q.ms:.1f} ms: {_short(q.sql)}")
            found.extend(f"Seq Scan on {t}: {_short(q.sql)}" for t in q.seq_scans)
        return found


def _short(sql: str) -> str:
    return " ".join(sql.split())[:110]


def _seq_scans(node: dict[str, Any], large: set[str]) -> list[str]:
    found = []
    if node.get("Node Type") == "Seq Scan" and node.get("Relation Name") in large:
        found.append(str(node["Relation Name"]))
    for child in node.get("Plans", []):
        found.extend(_seq_scans(child, large))
    return found


def _ids(owner_url: str, slug: str) -> dict[str, Any]:
    """The lab, its staff member, and one of each thing a screen opens."""
    from app.testing import session_headers

    engine = create_engine(owner_url)
    with engine.begin() as db:
        row = db.execute(
            text(
                "SELECT l.id AS lab, u.id AS user_id FROM labs l "
                "JOIN users u ON u.lab_id = l.id WHERE l.slug = :slug"
            ),
            {"slug": slug},
        ).first()
        if row is None:
            sys.exit(f"No {slug} lab: run `python -m app.scripts.perf_seed` first.")
        lab = row.lab
        sample = db.execute(
            text(
                "SELECT s.id, s.barcode, r.id AS request, r.patient_id FROM samples s "
                "JOIN requests r ON r.id = s.request_id "
                "WHERE s.lab_id = :lab AND s.status = 'released' ORDER BY s.id DESC LIMIT 1"
            ),
            {"lab": lab},
        ).one()
        test = db.execute(text("SELECT id FROM tests WHERE lab_id = :lab"), {"lab": lab}).scalar()
        headers = session_headers(
            db,
            lab,
            row.user_id,
            ("manager", "chief_scientist", "lab_scientist", "front_desk"),
            ("chem_path",),
        )
    engine.dispose()
    return {
        "headers": headers,
        "user": row.user_id,
        "sample": sample.id,
        "barcode": sample.barcode,
        "request": sample.request,
        "patient": sample.patient_id,
        "test": test,
        "slug": slug,
    }


def _screens(ids: dict[str, Any]) -> list[tuple[str, str, str, dict[str, Any] | None]]:
    """(screen, method, path, JSON body): what each screen asks the API for."""
    s, p, r = ids["sample"], ids["patient"], ids["request"]
    return [
        ("Home: front desk", "GET", "/v1/home/front-desk", None),
        ("Home: bench", "GET", "/v1/home/bench", None),
        ("Home: Manager's today", "GET", "/v1/home/today", None),
        ("Patients: recent", "GET", "/v1/patients/recent", None),
        ("Patients: search by name", "POST", "/v1/patients/search", {"query": "PERF12"}),
        ("Patients: search by phone", "POST", "/v1/patients/search", {"query": "2348000012"}),
        ("Patient", "GET", f"/v1/patients/{p}", None),
        ("Patient's requests", "GET", f"/v1/requests/for-patient/{p}", None),
        ("Request", "GET", f"/v1/requests/{r}", None),
        ("Request labels", "GET", f"/v1/requests/{r}/labels", None),
        ("Worklist", "GET", "/v1/samples/worklist?section=chem_path", None),
        ("Verification queue", "GET", "/v1/samples/verification?section=chem_path", None),
        ("Scan a barcode", "GET", f"/v1/samples/barcode/{ids['barcode']}", None),
        ("Result entry sheet", "GET", f"/v1/results/sample/{s}", None),
        ("Sample's reports", "GET", f"/v1/reports/sample/{s}", None),
        ("Critical alerts", "GET", "/v1/alerts", None),
        ("Audit log", "GET", "/v1/audit", None),
        ("Audit log: one sample", "GET", f"/v1/audit?barcode={ids['barcode']}", None),
        ("Audit log: samples area", "GET", "/v1/audit?area=samples", None),
        ("Statements", "GET", "/v1/statements", None),
        ("Tests", "GET", "/v1/catalogue/tests", None),
        ("Test", "GET", f"/v1/catalogue/tests/{ids['test']}", None),
        ("Specimens", "GET", "/v1/catalogue/specimens", None),
        ("Staff", "GET", "/v1/staff", None),
        ("Staff member", "GET", f"/v1/staff/{ids['user']}", None),
        ("Lab settings", "GET", "/v1/lab/settings", None),
        ("Signed-in user", "GET", "/v1/auth/me", None),
        ("Lab landing (public)", "GET", f"/v1/labs/{ids['slug']}/landing", None),
    ]


def run(slug: str = "perf-01") -> list[Screen]:
    settings = get_settings()
    if settings.environment in ("staging", "production"):
        sys.exit("Query checks run on a test database only.")
    if settings.migration_database_url is None:
        sys.exit("Set MIGRATION_DATABASE_URL first.")
    ids = _ids(settings.migration_database_url, slug)

    from fastapi.testclient import TestClient

    from app.core.db import get_engine
    from app.main import app

    owner = create_engine(settings.migration_database_url)
    with owner.connect() as db:
        large = set(
            db.execute(
                text(
                    "SELECT relname FROM pg_class WHERE relkind = 'r' "
                    "AND relnamespace = 'public'::regnamespace AND reltuples > :n"
                ),
                {"n": LARGE_TABLE_ROWS},
            ).scalars()
        )
    owner.dispose()

    current: list[Screen] = []
    busy = [False]

    def explain(conn: Any, _cursor: Any, statement: str, parameters: Any, *_: Any) -> None:
        reads = statement.lstrip()[:6].upper().startswith(("SELECT", "WITH"))
        if busy[0] or not current or not reads or "set_config(" in statement:
            return
        busy[0] = True
        try:
            plan = conn.exec_driver_sql(
                "EXPLAIN (ANALYZE, FORMAT JSON) " + statement, parameters
            ).scalar()
            top = (json.loads(plan) if isinstance(plan, str) else plan)[0]
            ms = float(top["Execution Time"]) + float(top["Planning Time"])
            current[-1].queries.append(Query(statement, ms, _seq_scans(top["Plan"], large)))
        except Exception as error:  # noqa: BLE001  # reported, never hidden
            current[-1].queries.append(Query(statement, 0.0, [], type(error).__name__))
        finally:
            busy[0] = False

    event.listen(get_engine().sync_engine, "after_cursor_execute", explain)
    options: dict[str, Any] = (
        {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
    )
    screens = []
    with TestClient(app, backend_options=options) as client:
        for name, method, path, body in _screens(ids):
            screen = Screen(name)
            current.append(screen)
            response = client.request(method, path, json=body, headers=ids["headers"])
            screen.status = response.status_code
            screens.append(screen)
    return screens


def report(screens: list[Screen]) -> str:
    lines = [
        f"Budget: every query under {BUDGET_MS:.0f} ms, no Seq Scan on a table over "
        f"{LARGE_TABLE_ROWS:,} rows.",
        "",
        "| Screen | Queries | Slowest (ms) | Result |",
        "|---|---|---|---|",
    ]
    for s in screens:
        slowest = max((q.ms for q in s.queries), default=0.0)
        verdict = "pass" if not s.failures else "**fail**: " + "; ".join(s.failures)
        lines.append(f"| {s.name} | {len(s.queries)} | {slowest:.1f} | {verdict} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--report", type=Path, help="also save the Markdown report here")
    parser.add_argument("--lab", default="perf-01", help="which perf lab to sign in to")
    args = parser.parse_args()
    screens = run(args.lab)
    text_report = report(screens)
    print(text_report)
    if args.report:
        args.report.write_text(text_report, encoding="utf-8")
    failed = [s.name for s in screens if s.failures]
    if failed:
        sys.exit(f"{len(failed)} screen(s) over budget: {', '.join(failed)}")
    print(f"All {len(screens)} screens within budget.")


if __name__ == "__main__":
    main()
