"""Result reports as stored PDFs (decision 041).

Revision ID: 0018
Revises: 0017
Created: 2026-12-06

- reports_pdf: one row per PDF made for a sample. Version 1 is the report made on
  release; each amendment adds the next version, marked `amended`. Earlier versions
  stay: they are what the patient and doctor were actually sent.
- The PDF itself lives in file storage (`storage_key`). Its SHA-256 is kept here, so
  a file changed in storage after the fact is caught when it is read back.
- `source_event_id` is the outbox event that asked for it: unique, so a job that runs
  twice can never add a second report for the same event.
- Never updated or deleted by the app: SELECT and INSERT only.
- outbox gets a small index of failed events, so "did this sample's report fail?" on
  the review page never scans a lab's whole event history.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TYPE report_kind AS ENUM ('preliminary', 'final', 'amended');

    CREATE TABLE reports_pdf (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      sample_id uuid NOT NULL,
      version integer NOT NULL CHECK (version >= 1),
      kind report_kind NOT NULL,
      storage_key text NOT NULL CHECK (length(storage_key) <= 300),
      sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
      size_bytes integer NOT NULL CHECK (size_bytes > 0),
      source_event_id uuid NOT NULL,
      generated_at timestamptz NOT NULL DEFAULT now(),
      CONSTRAINT reports_pdf_lab_id_sample_id_fkey FOREIGN KEY (lab_id, sample_id)
        REFERENCES samples (lab_id, id),
      CONSTRAINT reports_pdf_one_version UNIQUE (lab_id, sample_id, version),
      CONSTRAINT reports_pdf_once_per_event UNIQUE (lab_id, source_event_id)
    );

    ALTER TABLE reports_pdf ENABLE ROW LEVEL SECURITY;
    ALTER TABLE reports_pdf FORCE ROW LEVEL SECURITY;
    CREATE POLICY reports_pdf_tenant ON reports_pdf FOR ALL TO aliquot_app
      USING (lab_id = app_current_lab_id()) WITH CHECK (lab_id = app_current_lab_id());
    GRANT SELECT, INSERT ON reports_pdf TO aliquot_app;

    CREATE INDEX outbox_failed_idx ON outbox (lab_id) WHERE failed_at IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
    DROP INDEX outbox_failed_idx;
    DROP TABLE reports_pdf;
    DROP TYPE report_kind;
    """)
