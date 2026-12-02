"""Samples: one container per section and specimen type, with a barcode (decision 033).

Revision ID: 0011
Revises: 0010
Created: 2026-12-02

- A request's tests are grouped into containers: same section and same specimen
  type share one (FBS and RBS: one fluoride tube); each section gets its own, so each
  bench has its own tube.
- Barcode = lab number + section + container number (261202-0001-CP1), unique per
  lab, Code 128 on the label. It carries no patient data.
- The specimen's name and container are COPIED onto the sample, so the label and
  the bench always show what was collected, even if the catalogue changes later.
- sample_events keeps every status change (the timeline and turnaround times);
  append-only like the audit log.
All lab-owned: lab_id, composite tenant FKs, RLS enabled and forced, no DELETE.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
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
    CREATE TYPE sample_status AS ENUM (
      'awaiting_collection', 'collected', 'received', 'rejected',
      'in_progress', 'resulted', 'released');

    CREATE TABLE samples (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      request_id uuid NOT NULL,
      barcode text NOT NULL CHECK (barcode ~ '^[0-9]{6}-[0-9]{4}-[A-Z]{2}[0-9]{1,2}$'),
      section lab_section NOT NULL,
      specimen_type_id uuid NOT NULL,
      specimen_name text NOT NULL,
      container text NOT NULL,
      status sample_status NOT NULL DEFAULT 'awaiting_collection',
      collected_at timestamptz,
      collected_by uuid,
      received_at timestamptz,
      received_by uuid,
      rejected_at timestamptz,
      rejected_by uuid,
      rejection_reason text,
      due_at timestamptz,
      recollection_of_id uuid,
      created_at timestamptz NOT NULL DEFAULT now(),
      CONSTRAINT samples_lab_id_id_key UNIQUE (lab_id, id),
      CONSTRAINT samples_lab_id_barcode_key UNIQUE (lab_id, barcode),
      CONSTRAINT samples_lab_id_request_id_fkey FOREIGN KEY (lab_id, request_id)
        REFERENCES requests (lab_id, id),
      CONSTRAINT samples_lab_id_specimen_type_id_fkey FOREIGN KEY (lab_id, specimen_type_id)
        REFERENCES specimen_types (lab_id, id),
      CONSTRAINT samples_lab_id_collected_by_fkey FOREIGN KEY (lab_id, collected_by)
        REFERENCES users (lab_id, id),
      CONSTRAINT samples_lab_id_received_by_fkey FOREIGN KEY (lab_id, received_by)
        REFERENCES users (lab_id, id),
      CONSTRAINT samples_lab_id_rejected_by_fkey FOREIGN KEY (lab_id, rejected_by)
        REFERENCES users (lab_id, id),
      CONSTRAINT samples_lab_id_recollection_of_id_fkey FOREIGN KEY (lab_id, recollection_of_id)
        REFERENCES samples (lab_id, id)
    );
    CREATE INDEX samples_request_idx ON samples (lab_id, request_id);
    """
        + _tenant("samples", "SELECT, INSERT, UPDATE")
        + """
    CREATE TABLE sample_tests (
      lab_id uuid NOT NULL,
      sample_id uuid NOT NULL,
      test_id uuid NOT NULL,
      test_code text NOT NULL,
      PRIMARY KEY (lab_id, sample_id, test_id),
      CONSTRAINT sample_tests_lab_id_sample_id_fkey FOREIGN KEY (lab_id, sample_id)
        REFERENCES samples (lab_id, id),
      CONSTRAINT sample_tests_lab_id_test_id_fkey FOREIGN KEY (lab_id, test_id)
        REFERENCES tests (lab_id, id)
    );
    """
        + _tenant("sample_tests", "SELECT, INSERT")
        + """
    CREATE TABLE sample_events (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      sample_id uuid NOT NULL,
      from_status sample_status,
      to_status sample_status NOT NULL,
      at timestamptz NOT NULL DEFAULT now(),
      by_user uuid,
      note text CHECK (length(note) <= 500),
      CONSTRAINT sample_events_lab_id_sample_id_fkey FOREIGN KEY (lab_id, sample_id)
        REFERENCES samples (lab_id, id),
      CONSTRAINT sample_events_lab_id_by_user_fkey FOREIGN KEY (lab_id, by_user)
        REFERENCES users (lab_id, id)
    );
    CREATE INDEX sample_events_sample_idx ON sample_events (lab_id, sample_id, at);
    """
        + _tenant("sample_events", "SELECT, INSERT")
        + """
    -- History is never rewritten: no UPDATE or DELETE on sample_events.
    """
    )


def downgrade() -> None:
    op.execute("""
    DROP TABLE sample_events;
    DROP TABLE sample_tests;
    DROP TABLE samples;
    DROP TYPE sample_status;
    """)
