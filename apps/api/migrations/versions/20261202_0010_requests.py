"""Doctors, requests and their tests; payment; lab numbers (decision 031).

Revision ID: 0010
Revises: 0009
Created: 2026-12-02

- A request belongs to one patient, optionally a referring doctor (walk-ins are
  "self-referred"), and lists tests whose PRICE IS COPIED at the time of the
  request: later price changes never alter it (CLAUDE.md "snapshotted").
- Payment: awaiting -> paid (Front Desk, exact total) or pay_later (a Manager allows
  it). Labels print only after one of those (next slice).
- Lab numbers: YYMMDD-NNNN in the lab's timezone, one counter row per lab per day,
  bumped atomically, so two desks never get the same number.
All lab-owned: lab_id, composite tenant FKs, RLS enabled and forced, no DELETE.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tenant(table: str, grants: str) -> str:
    return f"""
    ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
    ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
    CREATE POLICY {table}_tenant ON {table} FOR ALL TO aliquot_app
      USING (lab_id = app_current_lab_id()) WITH CHECK (lab_id = app_current_lab_id());
    GRANT {grants} ON {table} TO aliquot_app;
    """


def upgrade() -> None:
    op.execute(
        """
    CREATE TYPE request_priority AS ENUM ('routine', 'stat');
    CREATE TYPE payment_status AS ENUM ('awaiting', 'paid', 'pay_later');
    CREATE TYPE payment_method AS ENUM ('cash', 'transfer', 'pos');

    CREATE TABLE doctors (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      name text NOT NULL CHECK (length(name) BETWEEN 1 AND 200),
      phone text CHECK (phone ~ '^[0-9]{8,15}$'),
      facility text CHECK (length(facility) <= 200),
      ward_or_clinic text CHECK (length(ward_or_clinic) <= 200),
      search_name text GENERATED ALWAYS AS (lower(name || ' ' || coalesce(facility, ''))) STORED,
      created_at timestamptz NOT NULL DEFAULT now(),
      created_by uuid NOT NULL,
      CONSTRAINT doctors_lab_id_id_key UNIQUE (lab_id, id),
      CONSTRAINT doctors_lab_id_created_by_fkey FOREIGN KEY (lab_id, created_by)
        REFERENCES users (lab_id, id)
    );
    CREATE INDEX doctors_search_name_trgm_idx ON doctors USING gin (search_name gin_trgm_ops);
    """
        + _tenant("doctors", "SELECT, INSERT, UPDATE")
        + """
    CREATE TABLE lab_no_counters (
      lab_id uuid NOT NULL REFERENCES labs (id),
      day date NOT NULL,
      last integer NOT NULL CHECK (last BETWEEN 1 AND 9999),
      PRIMARY KEY (lab_id, day)
    );
    """
        + _tenant("lab_no_counters", "SELECT, INSERT, UPDATE")
        + """
    CREATE TABLE requests (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      lab_no text NOT NULL CHECK (lab_no ~ '^[0-9]{6}-[0-9]{4}$'),
      patient_id uuid NOT NULL,
      doctor_id uuid,
      priority request_priority NOT NULL DEFAULT 'routine',
      clinical_details text CHECK (length(clinical_details) <= 2000),
      amount_kobo bigint NOT NULL CHECK (amount_kobo >= 0),
      payment_status payment_status NOT NULL DEFAULT 'awaiting',
      payment_method payment_method,
      paid_at timestamptz,
      paid_by uuid,
      pay_later_reason text CHECK (length(pay_later_reason) <= 500),
      created_at timestamptz NOT NULL DEFAULT now(),
      created_by uuid NOT NULL,
      CONSTRAINT requests_lab_id_id_key UNIQUE (lab_id, id),
      CONSTRAINT requests_lab_id_lab_no_key UNIQUE (lab_id, lab_no),
      CONSTRAINT requests_lab_id_patient_id_fkey FOREIGN KEY (lab_id, patient_id)
        REFERENCES patients (lab_id, id),
      CONSTRAINT requests_lab_id_doctor_id_fkey FOREIGN KEY (lab_id, doctor_id)
        REFERENCES doctors (lab_id, id),
      CONSTRAINT requests_lab_id_created_by_fkey FOREIGN KEY (lab_id, created_by)
        REFERENCES users (lab_id, id),
      CONSTRAINT requests_lab_id_paid_by_fkey FOREIGN KEY (lab_id, paid_by)
        REFERENCES users (lab_id, id),
      -- Paid means a method, a time and a person; anything else has none of those.
      CONSTRAINT requests_paid_has_details CHECK (
        (payment_status = 'paid') = (payment_method IS NOT NULL AND paid_at IS NOT NULL
                                      AND paid_by IS NOT NULL)),
      CONSTRAINT requests_pay_later_has_reason CHECK (
        (payment_status = 'pay_later') = (pay_later_reason IS NOT NULL))
    );
    -- A patient's request history, newest first.
    CREATE INDEX requests_patient_idx ON requests (lab_id, patient_id, created_at DESC);
    -- Today's front desk list.
    CREATE INDEX requests_created_idx ON requests (lab_id, created_at DESC);
    """
        + _tenant("requests", "SELECT, INSERT, UPDATE")
        + """
    CREATE TABLE request_items (
      lab_id uuid NOT NULL,
      request_id uuid NOT NULL,
      test_id uuid NOT NULL,
      section lab_section NOT NULL,
      -- Copied from the catalogue when the request was made (CLAUDE.md).
      price_kobo bigint NOT NULL CHECK (price_kobo >= 0),
      test_code text NOT NULL,
      test_name text NOT NULL,
      PRIMARY KEY (lab_id, request_id, test_id),
      CONSTRAINT request_items_lab_id_request_id_fkey FOREIGN KEY (lab_id, request_id)
        REFERENCES requests (lab_id, id),
      CONSTRAINT request_items_lab_id_test_id_fkey FOREIGN KEY (lab_id, test_id)
        REFERENCES tests (lab_id, id)
    );
    """
        + _tenant("request_items", "SELECT, INSERT")
    )


def downgrade() -> None:
    op.execute("""
    DROP TABLE request_items;
    DROP TABLE requests;
    DROP TABLE lab_no_counters;
    DROP TABLE doctors;
    DROP TYPE payment_method;
    DROP TYPE payment_status;
    DROP TYPE request_priority;
    """)
