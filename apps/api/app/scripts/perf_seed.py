"""The performance dataset (TESTING.md §9, decision 064): many labs, a million samples.

    uv run python -m app.scripts.perf_seed                  # 20 labs, 1,000,000 samples
    uv run python -m app.scripts.perf_seed --samples 20000  # a quick local run

Runs as the database owner, in SQL (`generate_series`), so millions of rows take
minutes, not hours. Each lab gets one staff member, a chemistry test with 6 result fields, and
patients and requests spread over three years; each sample is in a realistic state:
mostly released (with 6 results, its events and audit entries), some on the bench, some waiting for
verification, a few rejected. Every row is invented ("PERF" names, numbers made up).

Only for a database built for performance tests (CI's, or a local one): it refuses to
run when ENVIRONMENT is staging or production, and only ever creates labs `perf-NN`.
"""

import argparse
import sys
import time
from uuid import UUID

from sqlalchemy import Connection, create_engine, text

from app.core.config import get_settings
from app.core.ids import uuid7
from app.core.security import hash_password
from app.scripts.dev_db import migrate, set_app_role_password

PASSWORD = "perf-only-password-2026"  # noqa: S105  # invented, perf databases only
DAYS = 3 * 365  # requests spread over three years: lab numbers stay unique per day


def _lab(db: Connection, n: int) -> tuple[UUID, UUID, UUID, list[UUID]]:
    """One lab with its staff member, a chemistry test and six numeric result fields."""
    lab, user, specimen, test = uuid7(), uuid7(), uuid7(), uuid7()
    db.execute(
        text("INSERT INTO labs (id, name, slug) VALUES (:id, :name, :slug)"),
        {"id": lab, "name": f"Perf Lab {n:02d}", "slug": f"perf-{n:02d}"},
    )
    db.execute(
        text(
            "INSERT INTO lab_sections (lab_id, section) "
            "SELECT :lab, s FROM unnest(enum_range(NULL::lab_section)) s"
        ),
        {"lab": lab},
    )
    db.execute(
        text(
            "INSERT INTO users (id, lab_id, full_name, email, password_hash, status) "
            "VALUES (:id, :lab, :name, :email, :hash, 'active')"
        ),
        {
            "id": user,
            "lab": lab,
            "name": f"Perf Scientist {n:02d}",
            "email": f"scientist@perf-{n:02d}.example",
            "hash": hash_password(PASSWORD),
        },
    )
    # Every role, so one user can open every screen (each role's own screens).
    for role in ("manager", "chief_scientist", "lab_scientist", "front_desk"):
        db.execute(
            text(
                "INSERT INTO user_roles (lab_id, user_id, role) "
                "VALUES (:l, :u, CAST(:r AS staff_role))"
            ),
            {"l": lab, "u": user, "r": role},
        )
    db.execute(
        text("INSERT INTO user_sections (lab_id, user_id, section) VALUES (:l, :u, 'chem_path')"),
        {"l": lab, "u": user},
    )
    db.execute(
        text(
            "INSERT INTO specimen_types (id, lab_id, code, name, container) "
            "VALUES (:id, :lab, 'SERUM', 'Serum', 'Plain tube')"
        ),
        {"id": specimen, "lab": lab},
    )
    db.execute(
        text(
            "INSERT INTO tests (id, lab_id, section, code, name, specimen_type_id, price_kobo, "
            "tat_minutes) VALUES (:id, :lab, 'chem_path', 'EUCR', 'E/U/Cr', :spec, 600000, 120)"
        ),
        {"id": test, "lab": lab, "spec": specimen},
    )
    params = []
    for sort, (code, name) in enumerate(
        [
            ("NA", "Sodium"),
            ("K", "Potassium"),
            ("CL", "Chloride"),
            ("HCO3", "Bicarbonate"),
            ("UREA", "Urea"),
            ("CREA", "Creatinine"),
        ]
    ):
        pid = uuid7()
        params.append(pid)
        db.execute(
            text(
                "INSERT INTO parameters (id, lab_id, test_id, code, name, unit, decimals, sort) "
                "VALUES (:id, :lab, :test, :code, :name, 'mmol/L', 1, :sort)"
            ),
            {"id": pid, "lab": lab, "test": test, "code": code, "name": name, "sort": sort},
        )
    return lab, user, test, params


# One SQL statement per table per lab: generated rows, joined to what's already there.
_PATIENTS = """
INSERT INTO patients (id, lab_id, surname, other_names, sex, date_of_birth, phone, created_by)
SELECT gen_random_uuid(), :lab, 'PERF' || g, 'Patient ' || g,
       CAST(CASE WHEN g % 2 = 0 THEN 'M' ELSE 'F' END AS patient_sex),
       DATE '1950-01-01' + (g % 25000), '23480' || lpad(g::text, 8, '0'), :user
  FROM generate_series(1, :patients) g
"""
_REQUESTS = """
INSERT INTO requests (id, lab_id, lab_no, patient_id, amount_kobo, created_by, created_at,
                      payment_status, payment_method, paid_at, paid_by)
SELECT gen_random_uuid(), :lab,
       to_char(day, 'YYMMDD') || '-' || lpad((g / :days + 1)::text, 4, '0'),
       p.id, 600000, :user, day + interval '8 hours' + (g % 600) * interval '1 minute',
       'paid', 'cash', day + interval '8 hours', :user
  FROM generate_series(0, :samples - 1) g
  CROSS JOIN LATERAL (SELECT (current_date - (g % :days)) AS day) d
  -- Numbered once, joined by number: a hash join, not one lookup per request.
  JOIN (SELECT id, row_number() OVER (ORDER BY id) - 1 AS k
          FROM patients WHERE lab_id = :lab) p ON p.k = g % :patients
"""
_ITEMS = """
INSERT INTO request_items (lab_id, request_id, test_id, section, price_kobo, test_code, test_name)
SELECT :lab, r.id, :test, 'chem_path', 600000, 'EUCR', 'E/U/Cr'
  FROM requests r WHERE r.lab_id = :lab
"""
# State by the request's position: 90% released, 4% on the bench, 3% waiting for
# verification, 2% rejected, 1% still to collect.
_SAMPLES = """
INSERT INTO samples (id, lab_id, request_id, barcode, section, specimen_type_id, specimen_name,
                     container, status, collected_at, collected_by, received_at, received_by,
                     rejected_at, rejected_by, rejection_reason, due_at, is_stat, created_at)
SELECT gen_random_uuid(), :lab, r.id, r.lab_no || '-CP1', 'chem_path', st.id, 'Serum',
       'Plain tube', CAST(s.status AS sample_status),
       CASE WHEN s.status <> 'awaiting_collection' THEN r.created_at END,
       CASE WHEN s.status <> 'awaiting_collection' THEN :user END,
       CASE WHEN s.status NOT IN ('awaiting_collection', 'rejected')
            THEN r.created_at + interval '20 minutes' END,
       CASE WHEN s.status NOT IN ('awaiting_collection', 'rejected') THEN :user END,
       CASE WHEN s.status = 'rejected' THEN r.created_at + interval '15 minutes' END,
       CASE WHEN s.status = 'rejected' THEN :user END,
       CASE WHEN s.status = 'rejected' THEN 'haemolysed' END,
       r.created_at + interval '140 minutes', (n % 50 = 0), r.created_at
  FROM (SELECT r.*, row_number() OVER (ORDER BY r.id) AS n
          FROM requests r WHERE r.lab_id = :lab) r
  CROSS JOIN LATERAL (SELECT CASE
           WHEN n % 100 < 90 THEN 'released' WHEN n % 100 < 94 THEN 'in_progress'
           WHEN n % 100 < 97 THEN 'resulted' WHEN n % 100 < 99 THEN 'rejected'
           ELSE 'awaiting_collection' END AS status) s
  JOIN specimen_types st ON st.lab_id = :lab
"""
_SAMPLE_TESTS = """
INSERT INTO sample_tests (lab_id, sample_id, test_id, test_code)
SELECT :lab, s.id, :test, 'EUCR' FROM samples s WHERE s.lab_id = :lab
"""
_RUNS = """
INSERT INTO test_runs (id, lab_id, sample_id, test_id, status, current_version, entered_at,
                       entered_by, verified_at, verified_by, released_at)
SELECT gen_random_uuid(), :lab, s.id, :test,
       CAST(CASE s.status WHEN 'released' THEN 'released' ELSE 'entered' END AS test_run_status),
       1, s.received_at + interval '1 hour', :user,
       CASE WHEN s.status = 'released' THEN s.received_at + interval '90 minutes' END,
       CASE WHEN s.status = 'released' THEN :user END,
       CASE WHEN s.status = 'released' THEN s.received_at + interval '90 minutes' END
  FROM samples s WHERE s.lab_id = :lab AND s.status IN ('released', 'resulted')
"""
_RESULTS = """
INSERT INTO results (id, lab_id, test_run_id, parameter_id, version, parameter_code,
                     parameter_name, value_numeric, unit, flag, is_current, entered_by, entered_at)
SELECT gen_random_uuid(), :lab, t.id, p.id, 1, p.code, p.name,
       round((3 + random() * 140)::numeric, 1), 'mmol/L', CAST('N' AS result_flag), true,
       :user, t.entered_at
  FROM test_runs t JOIN parameters p ON p.lab_id = :lab AND p.test_id = :test
 WHERE t.lab_id = :lab
"""
_EVENTS = """
INSERT INTO sample_events (id, lab_id, sample_id, from_status, to_status, at, by_user)
SELECT gen_random_uuid(), :lab, s.id, CAST(e.from_status AS sample_status),
       CAST(e.to_status AS sample_status), e.at, :user
  FROM samples s
  CROSS JOIN LATERAL (VALUES
      ('collected', 'received', s.received_at),
      ('collected', 'rejected', s.rejected_at),
      ('resulted', 'released', s.received_at + interval '90 minutes'))
      AS e(from_status, to_status, at)
 WHERE s.lab_id = :lab AND (
       (e.to_status = 'received' AND s.received_at IS NOT NULL)
    OR (e.to_status = 'rejected' AND s.status = 'rejected')
    OR (e.to_status = 'released' AND s.status = 'released'))
"""
# The audit trail: what the lab did to each sample (the audit screen reads this).
_AUDIT = """
INSERT INTO audit_log (id, at, lab_id, actor_type, actor_id, action, entity, entity_id)
SELECT gen_random_uuid(), e.at, :lab, 'user', :user,
       'sample.' || e.to_status::text, 'sample', e.sample_id
  FROM sample_events e WHERE e.lab_id = :lab
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--labs", type=int, default=20)
    parser.add_argument("--samples", type=int, default=1_000_000, help="across all labs")
    args = parser.parse_args()

    settings = get_settings()
    if settings.environment in ("staging", "production"):
        sys.exit("The performance dataset is for test databases only.")
    if settings.migration_database_url is None:
        sys.exit("Set MIGRATION_DATABASE_URL first.")
    per_lab = args.samples // args.labs
    patients = max(per_lab // 5, 10)

    migrate()
    engine = create_engine(settings.migration_database_url)
    with engine.begin() as db:
        set_app_role_password(db, settings.database_url)
    started = time.monotonic()
    for n in range(1, args.labs + 1):
        with engine.begin() as db:
            if db.execute(
                text("SELECT 1 FROM labs WHERE slug = :s"), {"s": f"perf-{n:02d}"}
            ).first():
                print(f"perf-{n:02d} already there")
                continue
            lab, user, test, _ = _lab(db, n)
            values = {
                "lab": lab,
                "user": user,
                "test": test,
                "samples": per_lab,
                "patients": patients,
                "days": DAYS,
            }
            for statement in (
                _PATIENTS,
                _REQUESTS,
                _ITEMS,
                _SAMPLES,
                _SAMPLE_TESTS,
                _RUNS,
                _RESULTS,
                _EVENTS,
                _AUDIT,
            ):
                db.execute(text(statement), values)
        print(f"perf-{n:02d}: {per_lab:,} samples ({time.monotonic() - started:.0f} s)")
    with engine.begin() as db:
        db.execute(text("ANALYZE"))  # fresh statistics, as a live database would have
        counts = db.execute(
            text(
                "SELECT (SELECT count(*) FROM samples), (SELECT count(*) FROM results), "
                "(SELECT count(*) FROM sample_events), (SELECT count(*) FROM patients)"
            )
        ).one()
    print(
        f"Done in {time.monotonic() - started:.0f} s: {counts[0]:,} samples, {counts[1]:,} "
        f"results, {counts[2]:,} events, {counts[3]:,} patients. Sign-in: scientist@perf-NN.example"
    )


if __name__ == "__main__":
    main()
